<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Concerns\HasUuids;
use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;

/** A consumer's online withdrawal statement, exactly as sent. It changes no subscription or payment by itself. */
class WithdrawalStatement extends Model
{
    use HasUuids;

    protected $fillable = ['name', 'email', 'contract_reference', 'locale', 'customer_id', 'received_at'];

    public function uniqueIds(): array
    {
        return ['uuid'];
    }

    protected function casts(): array
    {
        return ['received_at' => 'datetime'];
    }

    public function customer(): BelongsTo
    {
        return $this->belongsTo(Customer::class);
    }

    /** Date and time with the zone named, for the receipt the consumer keeps. */
    public function receivedAtLabel(): string
    {
        return $this->received_at->copy()->timezone('Europe/Budapest')->format('Y-m-d H:i').' (Europe/Budapest)';
    }
}
