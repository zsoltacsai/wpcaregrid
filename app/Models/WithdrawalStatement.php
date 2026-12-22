<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Builder;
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
        return ['received_at' => 'datetime', 'receipt_queued_at' => 'datetime', 'owner_notice_queued_at' => 'datetime'];
    }

    /** @param Builder<self> $query */
    public function scopeMailPending(Builder $query): void
    {
        $query->where(fn (Builder $pending) => $pending->whereNull('receipt_queued_at')->orWhereNull('owner_notice_queued_at'));
    }

    public function customer(): BelongsTo
    {
        return $this->belongsTo(Customer::class);
    }

    /** The last day of the 14 days the seller has for the refund, in the same zone as the receipt. */
    public function refundDeadline(): string
    {
        return $this->received_at->copy()->timezone('Europe/Budapest')->addDays(14)->format('Y-m-d');
    }

    /** Date and time with the zone named, for the receipt the consumer keeps. */
    public function receivedAtLabel(): string
    {
        return $this->received_at->copy()->timezone('Europe/Budapest')->format('Y-m-d H:i').' (Europe/Budapest)';
    }
}
