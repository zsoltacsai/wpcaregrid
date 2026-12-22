<?php

namespace App\Models;

use App\Platform\DisasterRecovery\PlatformRecoveryHealth;
use Illuminate\Database\Eloquent\Concerns\HasUuids;
use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\HasMany;

class PlatformDatabaseBackup extends Model
{
    use HasUuids;

    protected $guarded = ['id', 'uuid'];

    public function uniqueIds(): array
    {
        return ['uuid'];
    }

    public function deliveries(): HasMany
    {
        return $this->hasMany(PlatformBackupDelivery::class);
    }

    /** The one freshness threshold (config platform_backup.max_verified_age_hours). */
    public static function maxVerifiedAgeHours(): int
    {
        return max(1, (int) config('platform_backup.max_verified_age_hours', 26));
    }

    /** The verified copy with the newest data. Not the last verified one: an old copy can be verified again at any time. */
    public static function newestVerified(): ?self
    {
        return self::query()->where('status', 'verified')->whereNotNull('verified_at')->latest('created_for_backup_at')->latest('id')->first();
    }

    /** Verified, and its data is younger than the threshold. A date in the future means a wrong clock. */
    public function isFresh(): bool
    {
        return $this->status === 'verified' && $this->verified_at !== null
            && $this->created_for_backup_at->between(now()->subHours(self::maxVerifiedAgeHours()), now()->addMinutes(5));
    }

    public function recoveryHealth(): PlatformRecoveryHealth
    {
        return match ($this->status) {
            'verified' => match (true) {
                ! $this->verified_at => PlatformRecoveryHealth::Degraded,
                ! $this->isFresh() => PlatformRecoveryHealth::Stale,
                default => PlatformRecoveryHealth::Healthy,
            },
            'verification_failed' => PlatformRecoveryHealth::VerificationFailed,
            'failed' => PlatformRecoveryHealth::Degraded,
            default => PlatformRecoveryHealth::Degraded,
        };
    }

    protected function casts(): array
    {
        return [
            'manifest' => 'array',
            'size_bytes' => 'integer',
            'created_for_backup_at' => 'datetime',
            'verified_at' => 'datetime',
            'expires_at' => 'datetime',
        ];
    }
}
