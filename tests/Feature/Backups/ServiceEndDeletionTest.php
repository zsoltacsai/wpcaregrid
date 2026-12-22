<?php

namespace Tests\Feature\Backups;

use App\Backups\BackupDeletion;
use App\Backups\BackupProtectionReason;
use App\Backups\BackupRefused;
use App\Backups\BackupStatus;
use App\Backups\RestoreStatus;
use App\Backups\ServiceEndRetention;
use App\Backups\Storage\BackupStorage;
use App\Backups\Storage\StorageManager;
use App\Billing\SubscriptionStatus;
use App\Models\Backup;
use App\Models\BackupOwnerPolicy;
use App\Models\PrivacyRetentionPolicy;
use App\Models\Website;
use App\Models\WebsiteEvent;
use App\Owner\SystemStatus;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Queue;
use PHPUnit\Framework\Attributes\DataProvider;
use Tests\Concerns\CreatesBackups;
use Tests\TestCase;

/** Backups of an ended subscription are deleted after the promised time, and never earlier (docs/BACKUP_ENGINE.md). */
class ServiceEndDeletionTest extends TestCase
{
    use CreatesBackups, RefreshDatabase;

    protected function setUp(): void
    {
        parent::setUp();
        $this->setUpBackups();
        config(['backup.service_end_deletion.enabled' => true]);
    }

    protected function tearDown(): void
    {
        $this->tearDownBackups();
        parent::tearDown();
    }

    private function site(int $endedDaysAgo = 31, string $url = 'https://company.example', array $subscription = []): Website
    {
        $website = $this->backupReadySite($url)['website'];
        $website->subscription->forceFill($subscription + ['status' => SubscriptionStatus::Canceled, 'ended_at' => now()->subDays($endedDaysAgo)])->save();

        return $website;
    }

    private function assertKept(Backup ...$backups): void
    {
        foreach ($backups as $backup) {
            $this->assertSame(BackupStatus::Verified, $backup->refresh()->status);
            $this->assertSame('not_requested', $backup->deletion_state);
            $this->assertFileExists($this->storageRoot.'/'.$backup->storage_path.'files.tar.gz');
        }
    }

    private function assertGone(Backup ...$backups): void
    {
        foreach ($backups as $backup) {
            $this->assertSame(BackupStatus::Deleted, $backup->refresh()->status);
            $this->assertSame('provider_confirmed', $backup->deletion_state);
            foreach (['files.tar.gz', 'database.sql.gz', 'manifest.json'] as $file) {
                $this->assertFileDoesNotExist($this->storageRoot.'/'.$backup->storage_path.$file);
            }
        }
    }

    private function refusal(Backup $backup): string
    {
        try {
            app(BackupDeletion::class)->removeAfterServiceEnd($backup);
        } catch (BackupRefused $refused) {
            return $refused->errorCode;
        }

        return 'deleted';
    }

    public function test_every_backup_including_the_last_goes_after_thirty_days_and_other_websites_are_untouched(): void
    {
        $ended = $this->site();
        $active = $this->backupReadySite('https://other.example')['website'];
        $mine = [$this->verifiedBackup($ended, at: now()->subDays(60)), $this->verifiedBackup($ended, at: now()->subDays(32))];
        $failed = $this->verifiedBackup($ended, at: now()->subDays(33));
        $failed->forceFill(['status' => BackupStatus::Failed])->save();
        $theirs = $this->verifiedBackup($active, at: now()->subDays(400));

        $this->artisan('backup:delete-after-service-end')->assertSuccessful()->expectsOutputToContain('Deleted 3, waiting 0, failed 0');

        $this->assertGone($failed, ...$mine);
        $this->assertKept($theirs);
        $event = WebsiteEvent::query()->where('event', 'backup.deletion_requested')->where('backup_id', $mine[1]->id)->sole();
        $this->assertSame('system', $event->actor);
        $this->assertSame('service_ended', $event->data['reason']);
        $this->artisan('backup:delete-after-service-end')->assertSuccessful()->expectsOutputToContain('Deleted 0, waiting 0, failed 0');
    }

    /** @return array<string, array{int, array<string, mixed>}> */
    public static function notDue(): array
    {
        return [
            'one day early' => [29, []],
            'active' => [400, ['status' => SubscriptionStatus::Active]],
            'past due' => [400, ['status' => SubscriptionStatus::PastDue]],
            'unpaid' => [400, ['status' => SubscriptionStatus::Unpaid]],
            'paused' => [400, ['status' => SubscriptionStatus::Paused]],
            'no end date' => [400, ['ended_at' => null, 'canceled_at' => '2020-01-01 00:00:00']],
        ];
    }

    #[DataProvider('notDue')]
    public function test_a_service_that_has_not_ended_long_enough_keeps_its_backups(int $days, array $subscription): void
    {
        $backup = $this->verifiedBackup($this->site($days, subscription: $subscription));

        $this->artisan('backup:delete-after-service-end')->assertSuccessful();
        $this->assertSame('SERVICE_NOT_ENDED', $this->refusal($backup));
        $this->assertKept($backup);
    }

    public function test_the_switch_recovery_mode_and_dry_run_delete_nothing(): void
    {
        $this->assertFalse((require base_path('config/backup.php'))['service_end_deletion']['enabled'], 'off by default');
        $website = $this->site();
        $backup = $this->verifiedBackup($website);

        $this->artisan('backup:delete-after-service-end', ['--dry-run' => true])->assertSuccessful()->expectsOutputToContain($website->uuid);
        foreach ([['backup.service_end_deletion.enabled' => false], ['backup.service_end_deletion.enabled' => 'true'],
            ['backup.service_end_deletion.enabled' => true, 'platform.recovery_mode' => true]] as $closed) {
            config($closed);
            $this->artisan('backup:delete-after-service-end')->assertSuccessful()->expectsOutputToContain('Off');
            $this->assertSame('SERVICE_END_DELETION_OFF', $this->refusal($backup));
        }
        $this->assertKept($backup);
    }

    public function test_the_owner_and_the_retention_policy_can_only_lengthen_the_time(): void
    {
        $website = $this->site(45);
        $backup = $this->verifiedBackup($website);
        $owner = BackupOwnerPolicy::query()->create(['subscription_id' => $website->subscription_id, 'daily_recovery_points' => 0,
            'weekly_recovery_points' => 0, 'monthly_recovery_points' => 0, 'desired_post_service_days' => 60, 'version' => 1]);
        $this->assertSame('SERVICE_NOT_ENDED', $this->refusal($backup));

        $owner->forceFill(['desired_post_service_days' => 0])->save();
        $retention = app(ServiceEndRetention::class);
        $this->assertTrue($retention->dueAt($website->subscription->refresh())->equalTo($website->subscription->ended_at->addDays(30)));

        $policy = fn (mixed $value) => PrivacyRetentionPolicy::query()->create(['policy_key' => 'RET-04', 'version' => PrivacyRetentionPolicy::query()->count() + 1,
            'category_code' => 'BACKUP', 'trigger_code' => 'service_ended_at', 'setting_type' => 'duration', 'technical_value' => $value,
            'action' => 'report_only', 'approval_status' => 'pending_review', 'owner_approval_status' => 'owner_approved',
            'legal_review_status' => 'wait_legal', 'accounting_review_status' => 'not_required', 'security_review_status' => 'wait_security', 'enabled' => true]);
        $policy(['value' => 5, 'unit' => 'days']);
        $this->assertSame(30, $retention->minimumDays());
        $policy(['value' => 90, 'unit' => 'days']);
        $this->assertSame(90, $retention->minimumDays());
        $this->assertSame('SERVICE_NOT_ENDED', $this->refusal($backup));
        $policy(['value' => 1, 'unit' => 'years']);
        $this->assertNull($retention->minimumDays(), 'an unreadable policy deletes nothing');
        $this->assertSame('SERVICE_NOT_ENDED', $this->refusal($backup));
        $this->assertKept($backup);
    }

    public function test_a_hold_or_a_running_restore_keeps_the_backup_until_it_is_released(): void
    {
        $website = $this->site();
        [$held, $restoring, $free] = [$this->verifiedBackup($website), $this->verifiedBackup($website), $this->verifiedBackup($website)];
        $hold = $held->protectionHolds()->create(['website_id' => $website->id, 'reason_code' => BackupProtectionReason::LegalHold->value, 'held_at' => now()]);
        $restore = $website->restores()->create(['backup_id' => $restoring->id, 'status' => RestoreStatus::ManualRecoveryRequired, 'scope' => 'full', 'requested_by' => 'test', 'confirmed_at' => now()]);

        $this->artisan('backup:delete-after-service-end')->assertSuccessful()->expectsOutputToContain('Deleted 1, waiting 1, failed 0');
        $this->assertGone($free);
        $this->assertKept($held, $restoring);
        $this->assertSame('BACKUP_HELD', $this->refusal($held));

        $hold->forceFill(['released_at' => now()])->save();
        $restore->forceFill(['status' => RestoreStatus::Restored])->save();
        $this->artisan('backup:delete-after-service-end')->assertSuccessful();
        $this->assertGone($held, $restoring);
    }

    public function test_a_storage_outage_is_never_reported_as_deleted_and_the_next_run_finishes(): void
    {
        $website = $this->site(40);
        $backups = [];
        foreach (range(1, 5) as $i) {
            $backups[] = $this->verifiedBackup($website, at: now()->subDays(40 + $i));
        }
        $real = app(StorageManager::class)->provider('local');
        $down = \Mockery::mock(BackupStorage::class);
        $down->shouldNotReceive('delete');
        app(StorageManager::class)->set('local', $down);

        $this->artisan('backup:delete-after-service-end')->assertFailed()->expectsOutputToContain('Deleted 0, waiting 0, failed 3');
        $this->assertSame(0, Backup::query()->where('status', BackupStatus::Deleted)->count());
        $this->assertSame(1, app(ServiceEndRetention::class)->overdue());
        $this->assertSame('attention', $this->systemState());

        app(StorageManager::class)->set('local', $real);
        $this->artisan('backup:delete-after-service-end', ['--limit' => 2])->assertSuccessful()->expectsOutputToContain('Deleted 2');
        $this->artisan('backup:delete-after-service-end')->assertSuccessful()->expectsOutputToContain('Deleted 3');
        $this->assertGone(...$backups);
        $this->assertSame('healthy', $this->systemState());
    }

    public function test_an_ended_subscription_without_an_end_date_is_reported_to_the_owner(): void
    {
        $this->verifiedBackup($this->site(subscription: ['ended_at' => null]));
        config(['backup.service_end_deletion.enabled' => false]);

        $this->assertSame('attention', $this->systemState());
    }

    private function systemState(): string
    {
        Queue::fake();

        return collect(app(SystemStatus::class)->checks())->firstWhere('key', 'service_end_deletion')->status->value;
    }
}
