<?php

namespace App\Backups\Scheduling;

use App\Backups\BackupPolicy;
use App\Backups\BackupReason;
use App\Backups\BackupRefused;
use App\Backups\BackupService;
use App\Backups\BackupStatus;
use App\Compatibility\CapabilityReadiness;
use App\Compatibility\RequestCompatibilityCheck;
use App\Connector\ConnectorError;
use App\Connector\JobStatus;
use App\Connector\JobType;
use App\Connector\Presence;
use App\Models\Backup;
use App\Models\SubscriptionBackupEntitlement;
use App\Models\Website;
use App\Release\BackupSchedulerGate;
use App\Websites\AuditLog;
use Carbon\CarbonInterface;
use Illuminate\Support\Collection;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Log;

/**
 * Decides, for one website, whether a scheduled backup is due and queues it (docs/BACKUP_SCHEDULER.md).
 *
 * Cadence comes from the subscription's immutable backup entitlement (pricing catalogue) and is cross-checked with
 * BackupPolicy; nothing is configured per plan here. Each run returns one fixed outcome code per website. Nothing
 * is queued except through BackupService::request, so BackupPolicy, JobQueue (PROBONO has no backups, connector,
 * subscription) and CapabilityReadiness keep deciding.
 *
 * Windows: the first attempt of a window uses "daily:2026-12-07"; after a failed backup a retry uses
 * "daily:2026-12-07#2", "#3" ... up to backup.scheduler.max_attempts, each after a growing wait. Any backup of the
 * window that did not fail and was not deleted (queued ... verified, expired) satisfies it, so two runs can never queue two backups.
 */
final class ScheduledBackupPlanner
{
    public const QUEUED = 'queued';

    public const SATISFIED = 'satisfied';

    public const NOT_DUE = 'not_due';

    public const NO_ENTITLEMENT = 'no_entitlement';

    public const NOT_INCLUDED = 'not_included';

    public const OFFLINE = 'offline';

    public const BUSY = 'busy';

    public const BACKOFF = 'backoff';

    public const EXHAUSTED = 'exhausted';

    public const MISMATCH = 'entitlement_mismatch';

    public const CAPABILITY_BLOCKED = 'capability_blocked';

    public const REFRESH_REQUESTED = 'refresh_requested';

    public const REFRESH_PENDING = 'refresh_pending';

    public const REFRESH_REFUSED = 'refresh_refused';

    public const REFUSED = 'refused';

    /** requested_by of the evidence refresh jobs this planner asks for. */
    public const REFRESH_REQUESTED_BY = 'system:backup-scheduler';

    /** A deleted backup is gone: it never satisfies a window. It uses up an attempt (its window key stays taken). */
    private const FAILED_STATES = [BackupStatus::Failed, BackupStatus::Corrupt, BackupStatus::Deleted];

    private const BACKUP_JOBS = [JobType::BackupFiles, JobType::BackupDatabase, JobType::BackupFull];

    public function __construct(
        private readonly BackupPolicy $policy,
        private readonly BackupService $backups,
        private readonly CapabilityReadiness $readiness,
        private readonly RequestCompatibilityCheck $checks,
    ) {}

    /**
     * @param  bool  $mayRefresh  false right after fresh evidence arrived: never ask for another refresh then
     * @return array{outcome: string, detail?: string}
     */
    public function consider(Website $website, CarbonInterface $at, bool $mayRefresh = true): array
    {
        $subscription = $website->subscription;
        $entitlement = $subscription ? SubscriptionBackupEntitlement::query()
            ->where('subscription_id', $subscription->id)
            ->where('resolution', 'known')
            ->where('effective_at', '<=', $at)
            ->orderByDesc('effective_at')->orderByDesc('id')->first() : null;
        if (! $entitlement || ! $subscription?->status?->grantsAccess()) {
            return ['outcome' => self::NO_ENTITLEMENT];
        }

        $decision = $this->policy->for($website);
        if (! $decision->eligible) {
            // PROBONO and every plan without backups end here: BackupPolicy states it, nothing overrides it.
            return ['outcome' => $decision->refusal === 'BACKUPS_NOT_INCLUDED' ? self::NOT_INCLUDED : self::REFUSED, 'detail' => (string) $decision->refusal];
        }

        $window = BackupPolicy::window((string) $entitlement->cadence, $at);
        if ($window === null) {
            return ['outcome' => self::NOT_DUE];
        }
        if ($decision->frequency !== $entitlement->cadence) {
            return ['outcome' => self::MISMATCH]; // catalogue and entitlement disagree: fail closed
        }

        $attempts = $this->windowBackups($website, $window);
        $failed = $attempts->filter(fn (Backup $backup) => $this->failed($backup));
        if ($attempts->count() > $failed->count()) {
            return ['outcome' => self::SATISFIED];
        }
        $failures = $failed->count();
        if ($failures >= $this->maxAttempts()) {
            return ['outcome' => self::EXHAUSTED, 'detail' => $window];
        }
        if ($failures > 0) {
            $last = $failed->map(fn (Backup $backup) => $backup->failed_at ?? $backup->completed_at ?? $backup->created_at)->max();
            if ($last !== null && $last->copy()->addMinutes($failures * max(1, (int) config('backup.scheduler.retry_backoff_minutes', 60)))->isFuture()) {
                return ['outcome' => self::BACKOFF];
            }
        }

        if ($website->presence() !== Presence::Connected) {
            return ['outcome' => self::OFFLINE];
        }
        if ($busy = $this->busyReason($website)) {
            return ['outcome' => self::BUSY, 'detail' => $busy];
        }

        $jobType = $decision->type->jobType();
        $refusal = $this->readiness->refusal($website, $jobType);
        if ($refusal === null && ! $this->evidenceLastsLongEnough($website)) {
            $refusal = 'COMPATIBILITY_UNKNOWN_OR_STALE';
        }
        if ($refusal === 'COMPATIBILITY_UNKNOWN_OR_STALE') {
            return $mayRefresh ? $this->requestRefresh($website) : ['outcome' => self::REFRESH_PENDING];
        }
        if ($refusal !== null) {
            return ['outcome' => self::CAPABILITY_BLOCKED, 'detail' => $refusal];
        }

        $scheduleWindow = $failures === 0 ? $window : $window.'#'.($failures + 1);
        try {
            $this->backups->request($website, BackupReason::Scheduled, 'scheduler', null, ['schedule_window' => $scheduleWindow]);
        } catch (BackupRefused $e) {
            // ALREADY_SCHEDULED is only "satisfied" when a backup of this window really exists and did not fail.
            if ($e->errorCode === 'ALREADY_SCHEDULED') {
                $existing = $this->windowBackups($website, $window);
                if ($existing->count() > $existing->filter(fn (Backup $backup) => $this->failed($backup))->count()) {
                    return ['outcome' => self::SATISFIED, 'detail' => $e->errorCode];
                }
            }

            return ['outcome' => self::REFUSED, 'detail' => $e->errorCode];
        }

        return ['outcome' => self::QUEUED, 'detail' => $scheduleWindow];
    }

    /**
     * Fresh evidence has just been stored for this website (InventoryIngest): queue the backup that was waiting for it,
     * if one is due. Never asks for another refresh. Never throws into the ingest.
     */
    public function evidenceRefreshed(Website $website): void
    {
        try {
            $gate = app(BackupSchedulerGate::class);
            if (! $gate->allowed() || ($uuids = $gate->websiteUuids()) !== null && ! in_array(strtolower((string) $website->uuid), $uuids, true)) {
                return;
            }
            $website->loadMissing(['subscription', 'activeConnector', 'capabilitySnapshot']);
            if ($website->syntheticFixture()->exists() || ! $website->activeConnector) {
                return;
            }
            $result = $this->consider($website, now()->utc(), mayRefresh: false);
            $this->report($website, $result);
        } catch (\Throwable $e) {
            report($e);
        }
    }

    /** Log what an operator or the Owner needs to see; quiet for the ordinary outcomes. Codes and UUIDs only. */
    public function report(Website $website, array $result): void
    {
        $outcome = $result['outcome'];
        if ($outcome === self::QUEUED) {
            Log::info('Scheduled backup queued.', ['website' => $website->uuid, 'window' => $result['detail'] ?? null]);
        } elseif ($outcome === self::EXHAUSTED) {
            // Once per window: the audit row is the customer/operator-visible record that backup is required but missing.
            $window = (string) ($result['detail'] ?? '');
            // Check and insert under the website row lock, so two concurrent runs cannot both write the row.
            $recorded = DB::transaction(function () use ($website, $window) {
                Website::query()->whereKey($website->id)->lockForUpdate()->first(['id']);
                if ($website->events()->where('event', 'backup.schedule_exhausted')->where('data->window', $window)->exists()) {
                    return false;
                }
                AuditLog::record($website, 'backup.schedule_exhausted', data: ['window' => $window, 'attempts' => $this->maxAttempts()]);

                return true;
            });
            if ($recorded) {
                Log::error('Scheduled backup retries used up.', ['website' => $website->uuid, 'window' => $window]);
                app(ExhaustedBackupNotifier::class)->notify($website, $window, $this->maxAttempts());
            }
        } elseif (in_array($outcome, [self::CAPABILITY_BLOCKED, self::REFRESH_REFUSED, self::MISMATCH, self::REFUSED], true)) {
            $key = 'backup-scheduler:warned:'.$website->uuid.':'.$outcome.':'.($result['detail'] ?? '');
            if (Cache::add($key, true, now()->addHours(6))) {
                Log::warning('Scheduled backup not queued.', ['website' => $website->uuid, 'outcome' => $outcome, 'code' => $result['detail'] ?? null]);
            }
        }
    }

    /** @return array{outcome: string, detail?: string} */
    private function requestRefresh(Website $website): array
    {
        $key = 'backup-scheduler:refresh:'.$website->uuid;
        if (! Cache::add($key, true, now()->addMinutes((int) config('backup.scheduler.refresh_cooldown_minutes')))) {
            return ['outcome' => self::REFRESH_PENDING];
        }
        try {
            $queued = $this->checks->requestRecorded($website, self::REFRESH_REQUESTED_BY, 'system', 'backup_scheduler');
        } catch (ConnectorError $e) {
            Cache::forget($key);

            return ['outcome' => self::REFRESH_REFUSED, 'detail' => 'JOB_NOT_ALLOWED'];
        }

        return ['outcome' => $queued ? self::REFRESH_REQUESTED : self::REFRESH_PENDING];
    }

    /** At least one attempt per window, whatever a partial or stale configuration says. */
    private function maxAttempts(): int
    {
        return max(1, (int) config('backup.scheduler.max_attempts', 3));
    }

    /**
     * The evidence must still be valid when the connector collects the job, not just now. Delivery itself is more
     * lenient (CapabilityReadiness adds compatibility.delivery_grace_seconds), so this margin is deliberately stricter:
     * a backup is only queued while the evidence would also pass without that grace.
     */
    private function evidenceLastsLongEnough(Website $website): bool
    {
        $checkedAt = $website->capabilitySnapshot?->checked_at;
        if ($checkedAt === null) {
            return false;
        }
        $remaining = (int) config('compatibility.operation_ttl_seconds') - $checkedAt->diffInSeconds(now(), false);

        return $remaining >= (int) config('backup.scheduler.min_evidence_remaining_seconds');
    }

    /** Something else already changes or reads this website's files/database: do not stack a backup on it. */
    private function busyReason(Website $website): ?string
    {
        if ($this->backups->inProgress($website)) {
            return 'backup_in_progress';
        }
        if ($website->restores()->get(['status'])->contains(fn ($restore) => $restore->status->isActive())) {
            return 'restore_active';
        }
        $active = [JobStatus::Queued, JobStatus::Waiting, JobStatus::Delivered];
        $types = array_merge(
            [JobType::UpdatePlugin, JobType::UpdateTheme, JobType::UpdateCore, JobType::Restore],
            JobType::securityChanges(),
            self::BACKUP_JOBS,
        );
        $job = $website->jobs()->whereIn('type', $types)->whereIn('status', $active)->latest('id')->first(['type']);

        return $job === null ? null : ($job->type->isUpdate() ? 'update_active' : 'job_active');
    }

    /** @return Collection<int, Backup> all backups of the window, including its retries */
    private function windowBackups(Website $website, string $window)
    {
        return $website->backups()
            ->where(fn ($query) => $query->where('schedule_window', $window)->orWhere('schedule_window', 'like', $window.'#%'))
            ->get(['id', 'status', 'failed_at', 'completed_at', 'created_at']);
    }

    private function failed(Backup $backup): bool
    {
        return in_array($backup->status, self::FAILED_STATES, true) || $backup->failed_at !== null;
    }
}
