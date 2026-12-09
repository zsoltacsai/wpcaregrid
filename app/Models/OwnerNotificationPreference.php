<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;

/** One row per Owner login. Absent row = defaults: e-mail on, push off. */
final class OwnerNotificationPreference extends Model
{
    /** Severity levels, matching App\Monitoring\MonitoringSeverity values. */
    public const SEVERITIES = ['critical', 'warning', 'info'];

    protected $guarded = ['id', 'user_id'];

    /** The stored row of this login, or an unsaved one bound to it. */
    public static function forUser(User $user): self
    {
        return self::query()->where('user_id', $user->id)->first() ?? (new self)->forceFill(['user_id' => $user->id]);
    }

    public function user(): BelongsTo
    {
        return $this->belongsTo(User::class);
    }

    protected function casts(): array
    {
        return [
            'critical_email' => 'boolean', 'critical_push' => 'boolean',
            'warning_email' => 'boolean', 'warning_push' => 'boolean',
            'info_email' => 'boolean', 'info_push' => 'boolean',
            'push_customized' => 'boolean',
        ];
    }
}
