<?php

namespace App\Compatibility;

use App\Connector\JobType;
use App\Models\Backup;
use App\Models\Website;

/** Enforces the capability layer independently from authorization and workflow checks. */
final class CapabilityReadiness
{
    /**
     * @param  \DateTimeInterface|null  $requestedAt  When a queued job was requested. At delivery the evidence
     *                                                must have been fresh when the operation was requested, so the
     *                                                connector's polling delay (bounded by the grace window) does not
     *                                                cancel an operation that was admitted on fresh evidence.
     */
    public function refusal(Website $website, JobType $type, array $payload = [], ?\DateTimeInterface $requestedAt = null): ?string
    {
        $required = match ($type) {
            JobType::UpdatePlugin, JobType::UpdateTheme, JobType::UpdateCore => [Capability::UpdateReady],
            JobType::BackupFiles => [[Capability::BackupReady, 'files']],
            JobType::BackupDatabase => [[Capability::BackupReady, 'database']],
            JobType::BackupFull => [[Capability::BackupReady, 'files'], [Capability::BackupReady, 'database']],
            JobType::Restore => [Capability::RestoreReady],
            JobType::SecurityScan => [Capability::SecurityScanReady],
            JobType::SecurityQuarantine, JobType::SecurityRestoreQuarantine, JobType::SecurityRepairFile, JobType::SecurityDisablePlugin => [Capability::SecurityRemediationReady],
            JobType::CreateAdminSession => [Capability::AdminAccessReady],
            default => [],
        };

        if ($required === []) {
            return null;
        }

        $snapshot = $website->capabilitySnapshot;
        if ($type === JobType::Restore && ! $this->restoreIsolationSupported($website)) {
            return 'RESTORE_ISOLATION_UNAVAILABLE';
        }

        $evidenceTtl = $this->requiresRecentPreflight($type)
            ? (int) config('compatibility.operation_ttl_seconds') + $this->deliveryGrace($type, $requestedAt)
            : null;
        if (! $snapshot || ! $snapshot->isFresh($evidenceTtl) || ! $snapshot->matchesCurrent($website, $website->activeConnector)) {
            return 'COMPATIBILITY_UNKNOWN_OR_STALE';
        }

        if ($type === JobType::Restore) {
            $backup = isset($payload['backup_uuid'])
                ? $website->backups()->where('uuid', $payload['backup_uuid'])->first()
                : null;
            if (! $backup) {
                return 'COMPATIBILITY_RESTORE_BACKUP_UNKNOWN';
            }

            $evaluated = app(CapabilityEvaluator::class)->evaluate($website, $website->activeConnector, $snapshot->facts, restoreBackup: $backup, restoreScope: (string) ($payload['scope'] ?? 'full'));

            return $this->statusRefusal($evaluated[Capability::RestoreReady->value]);
        }

        foreach ($required as $item) {
            [$capability, $scope] = is_array($item) ? $item : [$item, null];
            $key = $capability->value;
            $status = $scope === null
                ? $snapshot->status($capability)
                : CapabilityStatus::tryFrom((string) data_get($snapshot->capabilities, $key.'.scopes.'.$scope.'.status'));

            $refusal = $this->statusRefusal([
                'status' => $status?->value ?? CapabilityStatus::Unknown->value,
                'reasons' => data_get($snapshot->capabilities, $key.'.reasons', []),
            ], $key);
            if ($refusal !== null) {
                return $refusal;
            }
        }

        return null;
    }

    public function restoreRefusal(Website $website, Backup $backup, string $scope): ?string
    {
        return $this->refusal($website, JobType::Restore, ['backup_uuid' => $backup->uuid, 'scope' => $scope]);
    }

    /** One fresh, server-approved provider identity controls both interfaces and dispatch. */
    public function restoreIsolationSupported(Website $website): bool
    {
        $snapshot = $website->capabilitySnapshot;
        if (! $snapshot
            || ! $snapshot->isFresh((int) config('compatibility.operation_ttl_seconds'))
            || ! $snapshot->matchesCurrent($website, $website->activeConnector)) {
            return false;
        }

        $providerId = data_get($snapshot->facts, 'restore_isolation_provider_id');

        return is_string($providerId)
            && $providerId !== ''
            && in_array($providerId, (array) config('compatibility.restore_isolation_provider_ids', []), true);
    }

    private function statusRefusal(array $result, ?string $key = null): ?string
    {
        $status = CapabilityStatus::tryFrom((string) ($result['status'] ?? '')) ?? CapabilityStatus::Unknown;
        if ($status === CapabilityStatus::Pass) {
            return null;
        }
        if ($status === CapabilityStatus::Warn && ($result['reasons'] ?? []) === ['CONNECTOR_UPDATE_RECOMMENDED']) {
            return null;
        }

        return 'COMPATIBILITY_'.($key ?? Capability::RestoreReady->value).'_'.$status->value;
    }

    /** Seconds the job has waited since it was requested, capped; never negative. */
    private function deliveryGrace(JobType $type, ?\DateTimeInterface $requestedAt): int
    {
        // Only backups and updates, which are admitted on fresh evidence and then wait for the
        // connector's next poll. Restore, security changes and admin sessions keep the strict window.
        $eligible = [JobType::BackupFiles, JobType::BackupDatabase, JobType::BackupFull, JobType::UpdatePlugin, JobType::UpdateTheme, JobType::UpdateCore];
        if ($requestedAt === null || ! in_array($type, $eligible, true)) {
            return 0;
        }
        $waited = max(0, now()->getTimestamp() - $requestedAt->getTimestamp());

        return min($waited, (int) config('compatibility.delivery_grace_seconds'));
    }

    private function requiresRecentPreflight(JobType $type): bool
    {
        return in_array($type, [
            JobType::UpdatePlugin,
            JobType::UpdateTheme,
            JobType::UpdateCore,
            JobType::BackupFiles,
            JobType::BackupDatabase,
            JobType::BackupFull,
            JobType::Restore,
            JobType::SecurityQuarantine,
            JobType::SecurityRestoreQuarantine,
            JobType::SecurityRepairFile,
            JobType::SecurityDisablePlugin,
            JobType::CreateAdminSession,
        ], true);
    }
}
