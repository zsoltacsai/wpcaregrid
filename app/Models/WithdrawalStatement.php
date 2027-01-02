<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Builder;
use Illuminate\Database\Eloquent\Concerns\HasUuids;
use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;

/**
 * A statement sent through one of the two public forms, exactly as sent: a consumer's withdrawal, or the termination of a
 * contract (§ 312k BGB). It changes no subscription or payment by itself.
 */
class WithdrawalStatement extends Model
{
    use HasUuids;

    public const WITHDRAWAL = 'withdrawal';

    public const TERMINATION = 'termination';

    protected $attributes = ['kind' => self::WITHDRAWAL, 'for_cause' => false];

    protected $fillable = ['kind', 'name', 'email', 'contract_reference', 'for_cause', 'reason', 'requested_end_on', 'period_ends_on', 'locale', 'customer_id', 'received_at'];

    public function uniqueIds(): array
    {
        return ['uuid'];
    }

    protected function casts(): array
    {
        return ['received_at' => 'datetime', 'receipt_queued_at' => 'datetime', 'owner_notice_queued_at' => 'datetime',
            'for_cause' => 'boolean', 'requested_end_on' => 'date', 'period_ends_on' => 'date'];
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

    public function isTermination(): bool
    {
        return $this->kind === self::TERMINATION;
    }

    /** @return array<string, string> the typed content with its labels, in the current language */
    public function contentLines(): array
    {
        return array_filter([
            __($this->kind.'.name') => $this->name,
            __($this->kind.'.email') => $this->email,
            __($this->kind.'.contract') => $this->contract_reference,
        ] + ($this->isTermination() ? [
            __('termination.type') => __('termination.'.($this->for_cause ? 'for_cause' : 'ordinary')),
            __('termination.reason') => (string) $this->reason,
            __('termination.end') => (string) $this->requested_end_on?->format('Y-m-d'),
        ] : []), fn (string $value) => $value !== '');
    }

    /** When the terminated contract ends. The customer's real period is only for mails to the customer's own address and the Owner. */
    public function endLabel(bool $withPeriod = true): string
    {
        $requested = $this->requested_end_on?->format('Y-m-d');
        if ($this->for_cause) {
            return $requested === null ? __('termination.ends_at_once') : __('termination.ends_on', ['date' => $requested]);
        }
        $periodEnd = $withPeriod ? $this->period_ends_on?->format('Y-m-d') : null;
        if ($periodEnd !== null && ($requested === null || $requested <= $periodEnd)) {
            return __('termination.ends_on', ['date' => $periodEnd]);
        }

        return $requested === null ? __('termination.ends_period') : __('termination.ends_period_after', ['date' => $requested]);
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
