<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;

/** One TOTP credential per owner/operator login. Secret and recovery hashes are encrypted at rest. */
class StaffMfaCredential extends Model
{
    protected $guarded = ['id'];

    protected $hidden = ['secret', 'recovery_codes', 'proof_token'];

    /** Every credential row carries its own random proof token; sessions are bound to it. */
    protected static function booted(): void
    {
        static::creating(function (self $credential): void {
            if (! is_string($credential->proof_token) || $credential->proof_token === '') {
                $credential->proof_token = bin2hex(random_bytes(32));
            }
        });
    }

    protected function casts(): array
    {
        return [
            'secret' => 'encrypted',
            'recovery_codes' => 'encrypted:array',
            'last_used_step' => 'integer',
            'confirmed_at' => 'datetime',
        ];
    }

    public function user(): BelongsTo
    {
        return $this->belongsTo(User::class);
    }
}
