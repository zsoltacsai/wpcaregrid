<?php

namespace App\Monitoring\Heartbeat;

use App\Backups\BackupPolicy;
use App\Connector\HealthStatus;
use App\Connector\Presence;
use App\Console\Commands\Backups\ScheduleBackups;
use App\Jobs\Monitoring\RecordWorkerPulse;
use App\Models\Backup;
use App\Models\PlatformDatabaseBackup;
use App\Models\SubscriptionBackupEntitlement;
use App\Models\Website;
use App\Owner\SystemStatus;
use App\Release\BackupSchedulerGate;
use App\Release\StagingWorkerQueuePolicy;
use Illuminate\Support\Carbon;
use Illuminate\Support\Facades\Cache;
use Throwable;

/**
 * Whether the condition behind each heartbeat holds right now. Pure reuse of the existing health sources, no second
 * calculation: SystemStatus (scheduler heartbeat, queue backlog), the worker pulses of monitoring:run, the platform backup
 * freshness threshold (PlatformDatabaseBackup::maxVerifiedAgeHours, the one named value), BackupSchedulerGate and the
 * backup-scheduler:last-run summary. Anything unreadable or unknown is Unhealthy, never Healthy.
 */
final class HeartbeatConditions
{
    /** Days of one backup cadence period (a month counted as 31 days). */
    private const PERIOD_DAYS = ['daily' => 1, 'weekly' => 7, 'monthly' => 31];

    public function __construct(
        private readonly SystemStatus $status,
        private readonly BackupSchedulerGate $gate,
    ) {}

    public function evaluate(HeartbeatName $name): HeartbeatState
    {
        try {
            return match ($name) {
                HeartbeatName::Scheduler => $this->scheduler(),
                HeartbeatName::Queue => $this->queue(),
                HeartbeatName::PlatformBackup => $this->platformBackup(),
                HeartbeatName::CustomerBackup => $this->customerBackup(),
            };
        } catch (Throwable) {
            return HeartbeatState::Unhealthy; // an unreadable source is not proof of health
        }
    }

    /** system:scheduler-heartbeat (written every minute by the scheduler) is fresh. */
    private function scheduler(): HeartbeatState
    {
        return $this->status->scheduler()->status === HealthStatus::Healthy ? HeartbeatState::Healthy : HeartbeatState::Unhealthy;
    }

    /**
     * No stuck job (SystemStatus queue backlog and configuration is not critical; leftover failed jobs alone are only a
     * warning there and do not stop the ping) and every monitored worker queue has a pulse that a worker really executed in the last 15 minutes.
     */
    private function queue(): HeartbeatState
    {
        if ($this->status->queue()->status === HealthStatus::Critical) {
            return HeartbeatState::Unhealthy;
        }
        if ((string) config('queue.connections.'.config('queue.default').'.driver') === 'sync') {
            return HeartbeatState::Unhealthy; // no worker exists, so none can be proven alive
        }

        $queues = StagingWorkerQueuePolicy::monitorableWorkerQueues((array) config('monitoring.worker_queues', []));
        if ($queues === []) {
            return HeartbeatState::Unhealthy;
        }
        foreach (array_keys($queues) as $queue) {
            // Only a pulse that a worker really executed counts (RecordWorkerPulse::lastPulseAt), not any monitoring write.
            $pulse = RecordWorkerPulse::lastPulseAt((string) $queue);
            if ($pulse === null || $pulse->lt(now()->subSeconds(RecordWorkerPulse::MAX_AGE_SECONDS))) {
                return HeartbeatState::Unhealthy;
            }
        }

        return HeartbeatState::Healthy;
    }

    /** The newest verified platform database backup is younger than platform_backup.max_verified_age_hours. */
    private function platformBackup(): HeartbeatState
    {
        $verifiedAt = PlatformDatabaseBackup::query()->where('status', 'verified')->whereNotNull('verified_at')->max('verified_at');
        if ($verifiedAt === null) {
            return HeartbeatState::Unhealthy;
        }

        return Carbon::parse($verifiedAt, 'UTC')->greaterThan(now()->subHours(PlatformDatabaseBackup::maxVerifiedAgeHours()))
            ? HeartbeatState::Healthy : HeartbeatState::Unhealthy;
    }

    /**
     * NotApplicable while the scheduler gate is closed (switch off, pilot closed, recovery mode ...). Otherwise Healthy
     * only when backup:schedule ran recently without errors and no serviced website is overdue.
     */
    private function customerBackup(): HeartbeatState
    {
        if ($this->gate->denial() !== null) {
            return HeartbeatState::NotApplicable;
        }

        $last = Cache::get(ScheduleBackups::LAST_RUN);
        if (! is_array($last) || isset($last['denied']) || ! is_string($last['at'] ?? null)) {
            return HeartbeatState::Unhealthy;
        }
        $maxAge = (int) config('monitoring.heartbeat.customer_backup_run_max_age_minutes', 30);
        if (Carbon::parse($last['at'])->lt(now()->subMinutes($maxAge)) || (int) ($last['counts']['error'] ?? 0) > 0) {
            return HeartbeatState::Unhealthy;
        }

        return $this->backupsNotProvenRunning() ? HeartbeatState::Unhealthy : HeartbeatState::Healthy;
    }

    /**
     * True when backups cannot be shown to be running for the websites the scheduler serves (same scope as backup:schedule:
     * subscription, active connector, no synthetic fixture, the gate's website list). Only two cases are skipped as "not
     * this heartbeat's business": the plan has no backups (PROBONO, BACKUPS_NOT_INCLUDED) and service is not active
     * (SUBSCRIPTION_INACTIVE / subscription without access). Any other refusal (no storage configured, no backup plan
     * configuration), a missing or unknown entitlement or cadence, a listed website that is not in scope, and a site whose
     * newest verified backup (or start of service) is older than cadence period x the overdue factor are problems. A site
     * whose connector is not reporting in is skipped: that is the connector alert, not a scheduler failure.
     */
    private function backupsNotProvenRunning(): bool
    {
        $factor = max(2, (int) config('monitoring.heartbeat.customer_backup_overdue_factor', 2));
        $now = now();
        $policy = app(BackupPolicy::class);

        $query = Website::query()
            ->whereNotNull('subscription_id')
            ->whereHas('activeConnector')
            ->whereDoesntHave('syntheticFixture')
            ->with(['subscription', 'customer', 'activeConnector']);
        if (($uuids = $this->gate->websiteUuids()) !== null) {
            // A listed website that is not in scope (typo, re-paired or recreated site) means nothing is backed up for it.
            $query->whereIn('uuid', $uuids);
            $found = (clone $query)->pluck('uuid')->map(fn ($uuid) => strtolower((string) $uuid))->all();
            if (array_diff(array_map('strtolower', $uuids), $found) !== []) {
                return true;
            }
        }

        $problem = false;
        $query->chunkById(100, function ($websites) use ($policy, $factor, $now, &$problem) {
            foreach ($websites as $website) {
                if (! $website->subscription?->status?->grantsAccess()) {
                    continue;
                }
                $decision = $policy->for($website);
                if (! $decision->eligible) {
                    if (in_array($decision->refusal, ['BACKUPS_NOT_INCLUDED', 'SUBSCRIPTION_INACTIVE'], true)) {
                        continue;
                    }
                    $problem = true; // for example STORAGE_NOT_CONFIGURED or NO_BACKUP_PLAN: backup:schedule only reports "refused"

                    return false;
                }

                $entitlement = SubscriptionBackupEntitlement::query()
                    ->where('subscription_id', $website->subscription_id)->where('resolution', 'known')
                    ->where('effective_at', '<=', $now)->orderByDesc('effective_at')->orderByDesc('id')->first();
                $days = self::PERIOD_DAYS[(string) $entitlement?->cadence] ?? null;
                if ($entitlement === null || $days === null) {
                    $problem = true; // a serviced site whose cadence is unknown is never scheduled

                    return false;
                }
                if ($website->presence() !== Presence::Connected) {
                    continue;
                }

                $verified = Backup::query()->where('website_id', $website->id)->verified()->max('verified_at');
                $since = $verified !== null
                    ? Carbon::parse($verified, 'UTC')
                    : collect([$website->activeConnector?->created_at, $entitlement->effective_at])->filter()->max();
                if ($since !== null && $since->lt($now->copy()->subDays($days * $factor))) {
                    $problem = true;

                    return false; // stop at the first problem site
                }
            }
        });

        return $problem;
    }
}
