<?php

namespace App\Models;

use App\Pricing\Currency;
use App\Pricing\Money;
use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;
use Illuminate\Support\Str;

/**
 * A refund or dispute reported by Stripe that a human has to look at
 * (docs/BILLING_RECONCILIATION_MARKERS.md). Visibility only: it is never read
 * by subscription, entitlement, invoice or customer-portal code.
 */
class BillingReconciliationMarker extends Model
{
    public const KIND_REFUND = 'refund';

    public const KIND_DISPUTE = 'dispute';

    public const STATUS_OPEN = 'open';

    public const STATUS_ACKNOWLEDGED = 'acknowledged';

    public const STATUS_RESOLVED = 'resolved';

    /** Stripe dispute statuses this application recognises; anything else is stored as "unknown". */
    public const DISPUTE_STATUSES = [
        'warning_needs_response', 'warning_under_review', 'warning_closed',
        'needs_response', 'under_review', 'won', 'lost', 'prevented',
    ];

    /** Dispute statuses that end the dispute. */
    public const DISPUTE_CLOSED_STATUSES = ['warning_closed', 'won', 'lost', 'prevented'];

    public const UNKNOWN_STATUS = 'unknown';

    protected $guarded = ['id'];

    protected static function booted(): void
    {
        static::creating(function (self $marker) {
            $marker->uuid ??= (string) Str::uuid();
        });
    }

    public function getRouteKeyName(): string
    {
        return 'uuid';
    }

    protected function casts(): array
    {
        return [
            'amount' => 'integer',
            'charge_amount' => 'integer',
            'acknowledged_at' => 'datetime',
            'resolved_at' => 'datetime',
            'last_stripe_event_at' => 'datetime',
        ];
    }

    public function customer(): BelongsTo
    {
        return $this->belongsTo(Customer::class);
    }

    public function subscription(): BelongsTo
    {
        return $this->belongsTo(Subscription::class);
    }

    public function billingInvoice(): BelongsTo
    {
        return $this->belongsTo(BillingInvoice::class);
    }

    public function acknowledgedBy(): BelongsTo
    {
        return $this->belongsTo(User::class, 'acknowledged_by_user_id');
    }

    public function resolvedBy(): BelongsTo
    {
        return $this->belongsTo(User::class, 'resolved_by_user_id');
    }

    public function isRefund(): bool
    {
        return $this->kind === self::KIND_REFUND;
    }

    public function isDispute(): bool
    {
        return $this->kind === self::KIND_DISPUTE;
    }

    public function isOpen(): bool
    {
        return $this->status === self::STATUS_OPEN;
    }

    public function disputeClosed(): bool
    {
        return in_array($this->external_status, self::DISPUTE_CLOSED_STATUSES, true);
    }

    /** full | partial | unknown (refunds only; derived from the stored integers, never guessed). */
    public function refundScope(): ?string
    {
        if (! $this->isRefund()) {
            return null;
        }
        if (! is_int($this->amount) || ! is_int($this->charge_amount) || $this->charge_amount <= 0) {
            return 'unknown';
        }

        return $this->amount >= $this->charge_amount ? 'full' : 'partial';
    }

    public function money(string $field = 'amount'): ?Money
    {
        $amount = $this->{$field};
        $currency = $this->currency;
        $config = is_string($currency) ? config("pricing.currencies.{$currency}") : null;
        if (! is_int($amount) || ! is_array($config) || ! isset($config['symbol'])) {
            return null;
        }

        return new Money($amount, Currency::fromConfig($currency, $config, 'en'));
    }
}
