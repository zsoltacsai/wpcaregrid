<?php

namespace Tests\Feature\Backups;

use App\Backups\BackupDeletion;
use App\Backups\BackupProtectionReason;
use App\Backups\BackupRefused;
use App\Backups\BackupStatus;
use App\Backups\RestoreStatus;
use App\Backups\ServiceEndRetention;
use App\Backups\Storage\BackupStorage;
use App\Backups\Storage\InspectableBackupStorage;
use App\Backups\Storage\LocalStorage;
use App\Backups\Storage\StorageManager;
use App\Backups\Storage\StorageUnavailable;
use App\Billing\SubscriptionStatus;
use App\Models\Backup;
use App\Models\BackupOwnerPolicy;
use App\Models\Customer;
use App\Models\PrivacyRetentionPolicy;
use App\Models\Subscription;
use App\Models\Website;
use App\Models\WebsiteEvent;
use App\Owner\SystemStatus;
use App\Websites\AssignWebsiteToSubscription;
use App\Websites\ReattachWebsite;
use App\Websites\WebsitePurchaseTarget;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\File;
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
        foreach ([['value' => PHP_INT_MAX, 'unit' => 'days'], ['value' => 1, 'unit' => 'years']] as $unreadable) {
            $policy($unreadable);
            $this->assertNull($retention->minimumDays(), 'an unreadable policy deletes nothing');
        }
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

    public function test_backups_missing_before_the_first_delete_are_never_confirmed_and_do_not_block_others(): void
    {
        $website = $this->site(40);
        $lost = [];
        foreach (range(1, 3) as $i) {
            $lost[] = $this->verifiedBackup($website, at: now()->subDays(60 + $i));
        }
        $good = $this->verifiedBackup($website, at: now()->subDays(41));
        // Another bucket or prefix: the recorded keys are not there.
        foreach ($lost as $backup) {
            File::deleteDirectory($this->storageRoot.'/'.$backup->storage_path);
        }

        $this->artisan('backup:delete-after-service-end')->assertFailed()->expectsOutputToContain('Deleted 0, waiting 0, failed 3');
        $this->artisan('backup:delete-after-service-end')->assertFailed()->expectsOutputToContain('Deleted 1, waiting 0, failed 3');
        $this->assertGone($good);
        foreach ($lost as $backup) {
            $this->assertSame(BackupStatus::Verified, $backup->refresh()->status);
            $this->assertNull($backup->objects_deleted_at);
            $this->assertSame(['missing_before_delete'], $backup->objectDeletions()->distinct()->pluck('last_error_code')->all());
        }
        $this->assertSame('attention', $this->systemState());
    }

    public function test_a_customer_who_came_back_keeps_the_backups_until_the_new_plan_has_a_website(): void
    {
        $website = $this->site(45);
        $backup = $this->verifiedBackup($website);
        $new = Subscription::factory()->for($website->customer)->create(['product_type' => $website->type]);

        $this->artisan('backup:delete-after-service-end')->assertSuccessful()->expectsOutputToContain('Deleted 0');
        $this->assertSame('SERVICE_NOT_ENDED', $this->refusal($backup));
        $this->assertSame('attention', $this->systemState());

        $moved = app(AssignWebsiteToSubscription::class)($website->customer, $new->uuid, new WebsitePurchaseTarget($website->url, $website->type));
        $this->assertTrue($moved->is($website));
        $this->assertSame($new->id, $moved->subscription_id);
        $this->artisan('backup:delete-after-service-end')->assertSuccessful()->expectsOutputToContain('Deleted 0');
        $this->assertKept($backup);
        $this->assertSame('healthy', $this->systemState());
    }

    public function test_the_same_address_can_be_added_again_only_after_its_subscription_ended(): void
    {
        $website = $this->site(5);
        $this->actingAs($website->customer->user);
        $draft = ['url' => $website->url, 'type' => 'woocommerce'];
        $this->post(route('account.websites.store'), $draft)->assertRedirect(route('account.websites.options'));

        foreach ([SubscriptionStatus::Active, SubscriptionStatus::PastDue, SubscriptionStatus::Unpaid] as $status) {
            $website->subscription->forceFill(['status' => $status])->save();
            $this->post(route('account.websites.store'), $draft)->assertSessionHasErrors('url');
            $new = Subscription::factory()->for($website->customer)->create(['product_type' => $website->type]);
            $this->assertFalse(app(ReattachWebsite::class)->attempt($website, $new, $website->type));
            $new->delete();
        }
        $website->subscription->forceFill(['status' => SubscriptionStatus::Canceled])->save();
        $foreign = Subscription::factory()->for(Customer::factory())->create();
        $this->assertFalse(app(ReattachWebsite::class)->attempt($website, $foreign, $website->type), 'never to another customer');
    }

    public function test_partial_and_corrupt_backups_of_several_websites_are_finished_within_the_limit(): void
    {
        $partial = $this->verifiedBackup($this->site(50));
        $real = new LocalStorage($this->storageRoot);
        $down = \Mockery::mock(InspectableBackupStorage::class);
        $down->allows('presence')->andReturnUsing(fn (string $key) => $real->presence($key));
        $down->allows('delete')->andReturnUsing(fn (string $key) => str_ends_with($key, 'manifest.json') ? throw new StorageUnavailable('synthetic') : $real->delete($key));
        app(StorageManager::class)->set('local', $down);
        $this->assertSame('DELETION_RECONCILIATION_REQUIRED', $this->refusal($partial));
        $this->assertSame('partially_deleted', $partial->refresh()->deletion_state);

        app(StorageManager::class)->set('local', $real);
        $corrupt = $this->verifiedBackup($this->site(40, 'https://two.example', ['status' => SubscriptionStatus::IncompleteExpired]));
        $corrupt->forceFill(['status' => BackupStatus::Corrupt])->save();
        app(BackupDeletion::class)->recordUnusableArtifactReconciliation($corrupt);
        $third = $this->verifiedBackup($this->site(35, 'https://three.example'));

        $this->artisan('backup:delete-after-service-end', ['--limit' => 2])->assertSuccessful()->expectsOutputToContain('Deleted 2');
        $this->artisan('backup:delete-after-service-end', ['--limit' => 2])->assertSuccessful()->expectsOutputToContain('Deleted 1');
        $this->assertGone($partial, $corrupt, $third);
    }

    public function test_an_operator_can_hold_and_release_a_backup(): void
    {
        $backup = $this->verifiedBackup($this->site());
        $this->artisan('backup:admin', ['action' => 'hold', 'uuid' => $backup->uuid])->assertSuccessful();
        $this->artisan('backup:admin', ['action' => 'hold', 'uuid' => $backup->uuid])->assertSuccessful();
        $this->assertSame(1, $backup->protectionHolds()->count());
        $this->assertSame('BACKUP_HELD', $this->refusal($backup));
        $this->assertSame(1, app(ServiceEndRetention::class)->held());
        $this->artisan('backup:admin', ['action' => 'release', 'uuid' => $backup->uuid])->assertSuccessful();
        $this->assertSame('deleted', $this->refusal($backup));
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
