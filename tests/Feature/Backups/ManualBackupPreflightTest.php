<?php

namespace Tests\Feature\Backups;

use App\Backups\BackupText;
use App\Compatibility\CapabilityReadiness;
use App\Connector\JobStatus;
use App\Connector\JobType;
use App\Models\Backup;
use App\Models\WebsiteJob;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Tests\Concerns\CreatesBackups;
use Tests\TestCase;

class ManualBackupPreflightTest extends TestCase
{
    use CreatesBackups, RefreshDatabase;

    protected function setUp(): void
    {
        parent::setUp();
        $this->setUpBackups();
    }

    protected function tearDown(): void
    {
        $this->tearDownBackups();
        parent::tearDown();
    }

    public function test_stale_and_missing_evidence_queue_one_check_and_require_an_explicit_retry(): void
    {
        foreach (['stale', 'missing'] as $state) {
            $site = $this->backupReadySite('https://'.$state.'.example');
            $website = $site['website'];
            if ($state === 'stale') {
                $website->capabilitySnapshot->update(['checked_at' => now()->subSeconds(301)]);
            } else {
                $website->capabilitySnapshot->delete();
            }
            $user = $website->customer->user;
            $this->actingAs($user);
            for ($i = 0; $i < 2; $i++) {
                $this->post(route('account.websites.backups.store', $website))
                    ->assertSessionHas('status', __('compatibility.operation_check_pending'));
            }
            $this->assertSame(1, $website->jobs()->where('type', JobType::SiteHealth)->count());
            // Polling/executing preflight remains active when the explicit button is pressed.
            $website->jobs()->update(['status' => JobStatus::Delivered, 'started_at' => now()]);
            // The explicit compatibility button shares the same deduplication.
            $this->post(route('account.websites.compatibility-check', $website));
            $this->assertSame(1, $website->jobs()->where('type', JobType::GetInventory)->count());
            $this->assertSame(1, $website->jobs()->where('type', JobType::SiteHealth)->count());
            $this->assertSame(0, $website->backups()->count());
            $this->assertSame('COMPATIBILITY_UNKNOWN_OR_STALE', app(CapabilityReadiness::class)->refusal($website->fresh(), JobType::BackupFull));

            $website->jobs()->update(['status' => JobStatus::Success]);
            $this->refreshCapabilityEvidence($website->fresh());
            $this->post(route('account.websites.backups.store', $website))
                ->assertSessionHas('status', __('backups.account.queued'));
            $this->post(route('account.websites.backups.store', $website))
                ->assertSessionHas('backup_error', __('backups.refusals.BACKUP_IN_PROGRESS'));
            $this->assertSame(1, $website->backups()->count());
        }
    }

    public function test_an_active_backup_job_without_a_backup_record_also_blocks_double_submit(): void
    {
        foreach ([JobStatus::Queued, JobStatus::Delivered] as $status) {
            $site = $this->backupReadySite('https://'.$status->value.'.example');
            $website = $site['website'];
            $website->jobs()->create(['type' => JobType::BackupFull, 'status' => $status, 'payload' => [], 'requested_by' => 'test']);
            $this->actingAs($website->customer->user)->post(route('account.websites.backups.store', $website))
                ->assertSessionHas('backup_error', __('backups.refusals.BACKUP_IN_PROGRESS'));
            $this->assertSame(1, $website->jobs()->count());
        }
        $this->assertSame(0, Backup::count());
    }

    public function test_foreign_requests_cannot_queue_preflight_or_backup_jobs(): void
    {
        $owner = $this->backupReadySite('https://owner.example');
        $foreign = $this->backupReadySite('https://foreign.example')['website'];
        $foreign->capabilitySnapshot->delete();
        $this->actingAs($owner['website']->customer->user)
            ->post(route('account.websites.backups.store', $foreign))->assertForbidden();
        $this->post(route('account.websites.compatibility-check', $foreign))->assertForbidden();
        $this->assertSame(0, WebsiteJob::count());
        $this->assertSame(0, Backup::count());
    }

    public function test_fresh_blocked_capability_is_explained_without_queueing_a_refresh_or_backup(): void
    {
        $site = $this->backupReadySite();
        $website = $site['website'];
        $snapshot = $website->capabilitySnapshot;
        $capabilities = $snapshot->capabilities;
        $capabilities['BACKUP_READY']['scopes']['files']['status'] = 'BLOCK';
        $snapshot->update(['capabilities' => $capabilities]);
        $this->actingAs($website->customer->user)->post(route('account.websites.backups.store', $website))
            ->assertSessionHas('backup_error', __('compatibility.operation_blocked'));
        $this->assertSame(0, WebsiteJob::count());
        $this->assertSame(0, Backup::count());
    }

    public function test_refresh_queue_failure_does_not_claim_a_check_or_backup_was_queued(): void
    {
        $site = $this->backupReadySite();
        $website = $site['website'];
        $website->capabilitySnapshot->delete();
        $website->activeConnector->update(['capabilities' => ['backup_files', 'backup_database', 'backup_full']]);
        $this->actingAs($website->customer->user)->post(route('account.websites.backups.store', $website))
            ->assertSessionHas('backup_error', __('compatibility.check_unavailable'));
        $this->assertSame(0, WebsiteJob::count());
        $this->assertSame(0, Backup::count());
    }

    public function test_refusal_messages_are_specific_in_both_customer_languages(): void
    {
        foreach (['en', 'hu'] as $locale) {
            app()->setLocale($locale);
            foreach (['JOB_NOT_ALLOWED', 'COMPATIBILITY_UNKNOWN_OR_STALE', 'COMPATIBILITY_BACKUP_READY_BLOCK', 'COMPATIBILITY_BACKUP_READY_UNKNOWN', 'COMPATIBILITY_UPDATE_READY_WARN'] as $code) {
                $message = BackupText::refusal($code);
                $this->assertNotSame(__('backups.refusals.default'), $message);
                $this->assertStringNotContainsString($code, $message);
            }
            $this->assertSame(__('backups.refusals.default'), BackupText::refusal('UNRECOGNIZED_INTERNAL_CODE'));
        }
    }
}
