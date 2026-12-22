<?php

namespace App\Platform\DisasterRecovery;

use App\Events\Platform\PlatformRecoverySignal;
use App\Models\PlatformDatabaseBackup;
use Carbon\CarbonInterface;
use Illuminate\Database\Eloquent\Builder;
use Illuminate\Support\Facades\Cache;
use RuntimeException;
use Throwable;

/**
 * Deletes copies of the platform database after their expiry date (docs/PLATFORM_DISASTER_RECOVERY.md).
 *
 * Nothing goes unless a fresh verified copy is really in the storage, and the newest verified copies never go. The row stays with
 * the status "deleted" as a record of the deletion; it holds no customer data.
 */
final class PlatformBackupExpiry
{
    /** The privacy notice promises at most 12 months, whatever expiry date an old row carries. */
    public const MAX_DAYS = 360;

    /** Verified copies with the newest data that stay whatever their date says, for example after a clock error. */
    private const ALWAYS_KEPT = 3;

    public function __construct(private readonly PlatformBackupStorage $storage) {}

    /** Default off; only an exact boolean true (StrictBool) enables. Platform recovery mode always stops it. */
    public function enabled(): bool
    {
        return config('platform_backup.expiry_deletion.enabled') === true && ! config('platform.recovery_mode');
    }

    /** @return Builder<PlatformDatabaseBackup> this environment's copies past their date, failed and unfinished ones included */
    public function due(?CarbonInterface $now = null): Builder
    {
        $now ??= now();

        return $this->own()->where('status', '<>', 'deleted')
            ->whereNotIn('id', $this->verified()->limit(self::ALWAYS_KEPT)->pluck('id'))
            ->where(fn (Builder $query) => $query->where('expires_at', '<=', $now)
                ->orWhere('created_for_backup_at', '<=', $now->copy()->subDays(self::MAX_DAYS)));
    }

    /** Rows of another environment, for example after a restore on a rehearsal host. They are never deleted from here. */
    public function foreign(): int
    {
        return PlatformDatabaseBackup::query()->where('source_environment', '<>', $this->environment())->where('status', '<>', 'deleted')->count();
    }

    /** Copies that several daily runs should already have deleted. */
    public function overdue(): int
    {
        return $this->due(now()->subDays(2))->count();
    }

    /** @return array{deleted: int, failed: int, blocked: bool} */
    public function apply(int $limit): array
    {
        $result = ['deleted' => 0, 'failed' => 0, 'blocked' => false];
        if (! $this->enabled() || ! $this->due()->exists()) {
            return $result;
        }

        // A verification running at the same time could mark a copy as verified after its files are gone.
        return Cache::lock(PlatformDatabaseBackupService::ARTIFACT_LOCK, 3600)->block(60, function () use ($limit, $result): array {
            if (! $this->freshCopyStored()) {
                $this->signal('no_fresh_verified_copy');

                return ['blocked' => true] + $result;
            }
            foreach ($this->due()->orderBy('created_for_backup_at')->limit($limit)->get() as $backup) {
                try {
                    $this->delete($backup);
                    $result['deleted']++;
                } catch (Throwable $error) {
                    report($error);
                    $this->signal('delete_failed', $backup->uuid);
                    $result['failed']++;
                }
            }

            return $result;
        });
    }

    /** Is a verified copy with young data really in the storage? */
    public function freshCopyStored(): bool
    {
        $newest = $this->verified()->first();
        // The age of the data counts, not verified_at: an old copy can be verified again at any time. A date in the future means a wrong clock.
        if ($newest === null || $newest->created_for_backup_at->gt(now()->addMinutes(5))
            || $newest->created_for_backup_at->lt(now()->subHours(PlatformDatabaseBackup::maxVerifiedAgeHours()))) {
            return false;
        }
        try {
            $disk = $this->storage->disk($newest->storage_disk);

            return $disk->exists($newest->manifest_object_key) && $disk->exists($newest->object_key)
                && $disk->size($newest->object_key) === $newest->size_bytes;
        } catch (Throwable $error) {
            report($error);

            return false;
        }
    }

    private function delete(PlatformDatabaseBackup $backup): void
    {
        $disk = $this->storage->disk($backup->storage_disk);
        // Repeating this after an interruption is harmless: the row is marked only once both files are gone.
        foreach ([$backup->object_key, $backup->manifest_object_key] as $key) {
            $disk->delete($key);
            if ($disk->exists($key)) {
                throw new RuntimeException('An expired platform backup file is still in the storage after its deletion.');
            }
        }
        $backup->getConnection()->transaction(function () use ($backup): void {
            $backup->forceFill(['status' => 'deleted'])->save();
            $backup->deliveries()->update(['upload_status' => 'deleted', 'retention_status' => 'deleted']);
        });
    }

    /** @return Builder<PlatformDatabaseBackup> newest data first */
    private function verified(): Builder
    {
        return $this->own()->where('status', 'verified')->whereNotNull('verified_at')->latest('created_for_backup_at')->latest('id');
    }

    /** @return Builder<PlatformDatabaseBackup> */
    private function own(): Builder
    {
        return PlatformDatabaseBackup::query()->where('source_environment', $this->environment());
    }

    private function environment(): string
    {
        return (string) (config('platform.deployment_environment') ?: app()->environment());
    }

    private function signal(string $reason, ?string $uuid = null): void
    {
        event(new PlatformRecoverySignal(PlatformRecoverySignal::RETENTION_CLEANUP_FAILED, ['reason' => $reason, 'backup_uuid' => $uuid]));
    }
}
