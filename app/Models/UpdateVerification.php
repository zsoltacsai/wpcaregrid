<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Concerns\HasUuids;
use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;

/** A manual functional check an operator recorded for one update job. Append-only. */
class UpdateVerification extends Model
{
    use HasUuids;

    public const UPDATED_AT = null;

    protected $guarded = ['id', 'uuid'];

    public function uniqueIds(): array
    {
        return ['uuid'];
    }

    /**
     * Append-only: a later check is a new row, a recorded one is never edited or removed through the model. The one
     * deliberate exception is the foreign-key cascade: deleting a website (or its job) removes its verifications with it.
     */
    protected static function booted(): void
    {
        static::updating(fn () => throw new \LogicException('An update verification is append-only.'));
        static::deleting(fn () => throw new \LogicException('An update verification is append-only.'));
    }

    protected function casts(): array
    {
        return ['checks' => 'array', 'created_at' => 'datetime'];
    }

    public function website(): BelongsTo
    {
        return $this->belongsTo(Website::class);
    }

    public function job(): BelongsTo
    {
        return $this->belongsTo(WebsiteJob::class, 'website_job_id');
    }

    public function operator(): BelongsTo
    {
        return $this->belongsTo(User::class, 'operator_user_id');
    }
}
