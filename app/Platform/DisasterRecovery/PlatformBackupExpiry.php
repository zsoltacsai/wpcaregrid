<?php

namespace App\Platform\DisasterRecovery;

use App\Events\Platform\PlatformRecoverySignal;
use App\Models\PlatformDatabaseBackup;
use Carbon\CarbonInterface;
use Illuminate\Database\Eloquent\Builder;
use RuntimeException;
use Throwable;

/**
 * Deletes copies of the platform database after their expiry date (docs/PLATFORM_DISASTER_RECOVERY.md).
 *
 * Nothing goes unless a fresh verified copy is really in the storage, and the newest verified copy never goes. The row stays with
 * the status "deleted": it proves the deletion and holds no customer data.
 */
final class PlatformBackupExpiry
{
    /** The privacy notice promises at most 12 months, whatever expiry date an old row carries. */
    public const MAX_DAYS = 360;

    public function __construct(private readonly PlatformBackupStorage $storage) {}

    /** Default off; only an exact boolean true (StrictBool) enables. Platform recovery mode always stops it. */
    public function enabled(): bool
    {
        return config('platform_backup.expiry_deletion.enabled') === true && ! config('platform.recovery_mode');
    }

    /** @return Builder<PlatformDatabaseBackup> copies past their date, failed and unfinished ones included */
    public function due(?CarbonInterface $now = null): Builder
    {
        $now ??= now();
        $newest = $this->newestVerified()?->id;

        return PlatformDatabaseBackup::query()->where('status', '<>', 'deleted')
            ->when($newest !== null, fn (Builder $query) => $query->whereKeyNot($newest))
            ->where(fn (Builder $query) => $query->where('expires_at', '<=', $now)
                ->orWhere('created_for_backup_at', '<=', $now->copy()->subDays(self::MAX_DAYS)));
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

    private function newestVerified(): ?PlatformDatabaseBackup
    {
        return PlatformDatabaseBackup::query()->where('status', 'verified')->whereNotNull('verified_at')
            ->latest('verified_at')->latest('id')->first();
    }

    private function freshCopyStored(): bool
    {
        $newest = $this->newestVerified();
        if ($newest?->recoveryHealth() !== PlatformRecoveryHealth::Healthy) {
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

    private function signal(string $reason, ?string $uuid = null): void
    {
        event(new PlatformRecoverySignal(PlatformRecoverySignal::RETENTION_CLEANUP_FAILED, ['reason' => $reason, 'backup_uuid' => $uuid]));
    }
}
