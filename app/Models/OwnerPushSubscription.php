<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;

/** A browser/PWA push endpoint of one Owner login. Endpoint and keys are stored encrypted and never serialized. */
final class OwnerPushSubscription extends Model
{
    protected $guarded = ['id', 'user_id'];

    protected $hidden = ['endpoint', 'public_key', 'auth_token', 'endpoint_hash'];

    public function user(): BelongsTo
    {
        return $this->belongsTo(User::class);
    }

    public static function hashEndpoint(string $endpoint): string
    {
        return hash('sha256', $endpoint);
    }

    protected function casts(): array
    {
        return [
            'endpoint' => 'encrypted',
            'public_key' => 'encrypted',
            'auth_token' => 'encrypted',
            'last_success_at' => 'datetime',
            'last_failure_at' => 'datetime',
            'failure_count' => 'integer',
        ];
    }
}
