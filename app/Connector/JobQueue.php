<?php

namespace App\Connector;

use App\Backups\PreUpdateBackups;
use App\Compatibility\CapabilityReadiness;
use App\Models\Connector;
use App\Models\Website;
use App\Models\WebsiteJob;
use App\SyntheticFixtures\M14SecurityScanWindowService;
use App\SyntheticFixtures\SyntheticFixturePolicy;
use App\Websites\AuditLog;
use Illuminate\Support\Collection;
use Illuminate\Support\Facades\DB;
use Illuminate\Validation\ValidationException;

/**
 * Queues and hands out connector jobs. Authorisation is checked when a job
 * is queued and again when it is delivered, since the subscription or the
 * connector may have changed in between.
 */
final class JobQueue
{
    /**
     * Queue a job. Updates go through PreUpdateBackups: when the plan
     * requires it they wait for a verified backup first.
     *
     * @param  array<string, mixed>  $payload
     * @param  array{backup_id?: int, restore_id?: int, status?: JobStatus}  $links
     *
     * @throws ConnectorError when the job is not allowed
     * @throws ValidationException when the payload is invalid
     */
    public function queue(Website $website, JobType $type, array $payload = [], string $requestedBy = 'system', array $links = []): WebsiteJob
    {
        $job = $this->createJob($website, $type, $payload, $requestedBy, $links);
        if ($job->status === JobStatus::Queued) {
            app(CronNudge::class)->schedule($website->id);
        }

        return $job;
    }

    private function createJob(Website $website, JobType $type, array $payload, string $requestedBy, array $links): WebsiteJob
    {
        $payload = $type->validatePayload($payload);

        if (config('platform.recovery_mode') && ! $type->isSafeDuringPlatformRecovery()) {
            throw ConnectorError::jobNotAllowed('platform recovery mode is active');
        }

        if ($type === JobType::SecurityScan) {
            return DB::transaction(function () use ($website, $type, $payload, $requestedBy, $links) {
                app(M14SecurityScanWindowService::class)->lockGate();
                if ($reason = $this->refusal($website, $website->activeConnector, $type, $payload)) {
                    throw ConnectorError::jobNotAllowed($reason);
                }

                return $website->jobs()->create([
                    'type' => $type,
                    'payload' => $payload,
                    'status' => $links['status'] ?? JobStatus::Queued,
                    'requested_by' => $requestedBy,
                    'backup_id' => $links['backup_id'] ?? null,
                    'restore_id' => $links['restore_id'] ?? null,
                ]);
            });
        }

        if ($reason = $this->refusal($website, $website->activeConnector, $type, $payload)) {
            throw ConnectorError::jobNotAllowed($reason);
        }

        if ($type->isUpdate() && ! isset($links['status'])) {
            $job = app(PreUpdateBackups::class)->queueUpdate($website, $type, $payload, $requestedBy);
            AuditLog::record($website, 'update.requested', $job->backup, actor: $requestedBy, data: ['job' => $job->uuid, 'type' => $type->value, 'target' => self::updateTarget($payload), 'target_version' => $payload['target_version']]);

            return $job;
        }

        return $website->jobs()->create([
            'type' => $type,
            'payload' => $payload,
            'status' => $links['status'] ?? JobStatus::Queued,
            'requested_by' => $requestedBy,
            'backup_id' => $links['backup_id'] ?? null,
            'restore_id' => $links['restore_id'] ?? null,
        ]);
    }

    /** Queue the read-only refresh pair once, serialized with polling and pairing.
     * Running Connector work remains Delivered until its final result is reported.
     * Returns whether any new work was queued.
     */
    public function refreshCompatibility(Website $website, string $requestedBy): bool
    {
        return DB::transaction(function () use ($website, $requestedBy) {
            $website = Website::query()->whereKey($website->id)->lockForUpdate()->firstOrFail();
            if ($reason = $this->refusal($website, $website->activeConnector, JobType::GetInventory)) {
                throw ConnectorError::jobNotAllowed($reason);
            }

            $queued = false;
            foreach ([JobType::GetInventory, JobType::SiteHealth] as $type) {
                if ($website->jobs()->where('type', $type)
                    ->whereIn('status', [JobStatus::Queued, JobStatus::Delivered])->exists()) {
                    continue;
                }
                // Older Connectors without health support can still refresh inventory.
                if ($this->refusal($website, $website->activeConnector, $type) !== null) {
                    continue;
                }
                $this->queue($website, $type, requestedBy: $requestedBy);
                $queued = true;
            }

            return $queued;
        }, 3);
    }

    /** @return Collection<int, WebsiteJob> Jobs to hand to this connector now. */
    public function deliver(Connector $connector, bool $controlledExecution = false): Collection
    {
        return DB::transaction(fn () => $this->deliverLocked($connector, $controlledExecution), 3);
    }

    /** Serialize Connector polling with pairing and bind redelivery to its owner. */
    private function deliverLocked(Connector $connector, bool $controlledExecution): Collection
    {
        // Pairing and delivery use the same website lock. Re-read the
        // credential under that lock so a poll authenticated just before
        // re-pair cannot hand out work after the old connector is revoked.
        $website = Website::query()->whereKey($connector->website_id)->lockForUpdate()->first();
        $currentConnector = Connector::query()->whereKey($connector->id)->lockForUpdate()->first();
        if (! $website || ! $currentConnector?->isActive() || $currentConnector->website_id !== $website->id) {
            return collect();
        }
        $connector = $currentConnector;

        $synthetic = $website->syntheticFixture()->exists();
        if ($controlledExecution && ! $synthetic) {
            throw ConnectorError::jobNotAllowed('controlled execution is reserved for an explicitly configured synthetic fixture');
        }
        if ($synthetic) {
            $policy = app(SyntheticFixturePolicy::class);
            if ($controlledExecution && ! $policy->controlledPollingAllowed($website)) {
                throw ConnectorError::jobNotAllowed('controlled polling is not enabled for this configured synthetic fixture');
            }
        }

        $query = $website->jobs()
            ->where(function ($query) use ($connector) {
                $query->where('status', JobStatus::Queued)
                    ->orWhere(function ($query) use ($connector) {
                        $query->where('status', JobStatus::Delivered)
                            ->where('connector_id', $connector->id);
                    });
            })
            // Admin sessions need the customer's browser on the site: only handed out by a claim.
            ->where('type', '!=', JobType::CreateAdminSession)
            ->oldest('id');

        if ($synthetic && ! $controlledExecution) {
            // Pairing's initial health, inventory, and license checks use the
            // normal Connector poll. Destructive fixture jobs remain hidden.
            $query->whereIn('type', [JobType::GetInventory, JobType::SiteHealth, JobType::LicenseCheck]);
        }

        if (config('platform.recovery_mode')) {
            $query->whereIn('type', array_map(fn (JobType $type) => $type->value, array_filter(
                JobType::cases(),
                fn (JobType $type) => $type->isSafeDuringPlatformRecovery(),
            )));
        }

        $jobs = $query->limit($controlledExecution ? 1 : config('connector.jobs_per_poll'))->lockForUpdate()->get();

        return $jobs->filter(function (WebsiteJob $job) use ($website, $connector) {
            if ($job->type === JobType::SecurityScan) {
                return DB::transaction(function () use ($job, $website, $connector) {
                    app(M14SecurityScanWindowService::class)->lockGate();
                    $job->refresh();
                    if (! in_array($job->status, [JobStatus::Queued, JobStatus::Delivered], true)) {
                        return false;
                    }
                    if ($job->attempts >= config('connector.max_job_attempts')) {
                        $job->update(['status' => JobStatus::Expired, 'error' => ['code' => 'NOT_REPORTED', 'message' => 'The connector did not report a result.']]);
                        app(JobLifecycle::class)->finished($job);

                        return false;
                    }
                    if ($reason = $this->refusal($website, $connector, $job->type, $job->payload ?? [], $job)) {
                        $job->update(['status' => JobStatus::Cancelled, 'error' => ['code' => 'JOB_NOT_ALLOWED', 'message' => $reason]]);
                        app(JobLifecycle::class)->finished($job);

                        return false;
                    }
                    $job->forceFill([
                        'status' => JobStatus::Delivered,
                        'connector_id' => $connector->id,
                        'delivered_at' => now(),
                        'attempts' => $job->attempts + 1,
                    ])->save();
                    app(JobLifecycle::class)->delivered($job);

                    return true;
                });
            }
            if ($job->attempts >= config('connector.max_job_attempts')) {
                $job->update(['status' => JobStatus::Expired, 'error' => ['code' => 'NOT_REPORTED', 'message' => 'The connector did not report a result.']]);
                app(JobLifecycle::class)->finished($job);

                return false;
            }

            if ($reason = $this->refusal($website, $connector, $job->type, $job->payload ?? [], $job)) {
                $job->update(['status' => JobStatus::Cancelled, 'error' => ['code' => 'JOB_NOT_ALLOWED', 'message' => $reason]]);
                app(JobLifecycle::class)->finished($job);

                return false;
            }

            $job->forceFill([
                'status' => JobStatus::Delivered,
                'connector_id' => $connector->id,
                'delivered_at' => now(),
                'attempts' => $job->attempts + 1,
            ])->save();
            app(JobLifecycle::class)->delivered($job);

            return true;
        })->values();
    }

    private function planExcludesBackups(Website $website): bool
    {
        $internal = $website->subscription?->internal_plan;

        return $internal !== null && ! $internal->includesBackups();
    }

    /** What an update job changes: the plugin basename, theme stylesheet or "wordpress". */
    public static function updateTarget(array $payload): string
    {
        return (string) ($payload['plugin'] ?? $payload['stylesheet'] ?? 'wordpress');
    }

    /**
     * Why a job may not run for this website and connector, or null when it may.
     *
     * @param  array<string, mixed>  $payload
     */
    public function refusal(Website $website, ?Connector $connector, JobType $type, array $payload = [], ?WebsiteJob $job = null): ?string
    {
        if ($type === JobType::SecurityScan
            && ($windowRefusal = app(M14SecurityScanWindowService::class)->refusalForScan($website)) !== null) {
            return $windowRefusal;
        }

        if ($type === JobType::SecurityScan
            && $website->syntheticFixture()->exists()
            && $website->syntheticFixture()->first()?->purpose === config('m14_security_fixture.purpose')
            && ! app(M14SecurityScanWindowService::class)->scanJobAllowed($website, $payload, $job)) {
            return 'M14_SCAN_NOT_BOUND_TO_ACTIVE_WINDOW';
        }

        $capability = $type->requiredCapability($payload);

        if ($website->syntheticFixture()->exists()) {
            $refusal = match (true) {
                ! $connector?->isActive() || $connector->website_id !== $website->id => 'website is not connected',
                ! app(SyntheticFixturePolicy::class)->jobAllowed($website, $type, $payload) => 'synthetic test job is not enabled for this site',
                ! $connector->can($capability) => "connector does not support {$capability->value}",
                $type === JobType::Restore && $connector->presence() !== Presence::Connected => 'connector is not currently reporting in',
                default => null,
            };

            return $refusal ?? app(CapabilityReadiness::class)->refusal($website, $type, $payload, $job?->created_at);
        }

        $refusal = match (true) {
            ! $connector?->isActive() || $connector->website_id !== $website->id => 'website is not connected',
            ! $website->allowsServiceOperations($type === JobType::Restore ? 'restore' : 'service') => 'subscription is not active',
            ! $connector->can($capability) => "connector does not support {$capability->value}",
            // An internal plan that excludes backups (PROBONO): no backup or restore job is ever queued or
            // handed out, whatever created it. Checked again at delivery, so a job queued before the
            // plan was assigned is cancelled instead of released.
            ($type->isBackup() || $type === JobType::Restore) && $this->planExcludesBackups($website) => 'plan does not include backups',
            // Overwriting a site needs a connector that is reporting in right now.
            $type === JobType::Restore && config('backup.restore.enabled') !== true => 'restore is not enabled',
            $type === JobType::Restore && $connector->presence() !== Presence::Connected => 'connector is not currently reporting in',
            // Changing files for security needs a site that is reporting in, and the feature switched on.
            in_array($type, JobType::securityChanges(), true) && $connector->presence() !== Presence::Connected => 'connector is not currently reporting in',
            // Every security change, undoing a quarantine included, needs the remediation switch exactly on.
            in_array($type, JobType::securityChanges(), true) && config('security.remediation.enabled') !== true => 'security remediation is not enabled',
            default => null,
        };

        return $refusal ?? app(CapabilityReadiness::class)->refusal($website, $type, $payload, $job?->created_at);
    }
}
