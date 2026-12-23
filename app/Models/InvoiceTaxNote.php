<?php

namespace App\Models;

use App\Invoicing\InvoiceTreatment;
use Illuminate\Database\Eloquent\Builder;
use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;
use Illuminate\Support\Str;
use LogicException;

/** What to write on the invoice of one payment, why, and which invoice was issued for it (docs/INVOICE_DATA.md). Accounting evidence. */
class InvoiceTaxNote extends Model
{
    /** The VAT number is still being checked. */
    public const CHECKING = 'checking';

    /** A person has to decide before the invoice. */
    public const DECISION = 'decision';

    /** The invoice can be issued as the note says. */
    public const READY = 'ready';

    protected $guarded = ['*'];

    protected static function booted(): void
    {
        static::creating(function (self $note) {
            $note->uuid ??= (string) Str::uuid();
        });
        static::deleting(fn () => throw new LogicException('Invoice tax notes are accounting evidence and cannot be deleted.'));
    }

    protected function casts(): array
    {
        return [
            'treatment' => InvoiceTreatment::class,
            'reasons' => 'array',
            'next_check_at' => 'datetime',
            'decided_at' => 'datetime',
            'reopened_at' => 'datetime',
            'invoice_date' => 'date',
            'huf_amount' => 'integer',
            'recorded_at' => 'datetime',
        ];
    }

    public function getRouteKeyName(): string
    {
        return 'uuid';
    }

    public function billingInvoice(): BelongsTo
    {
        return $this->belongsTo(BillingInvoice::class);
    }

    public function billingIdentity(): BelongsTo
    {
        return $this->belongsTo(CustomerBillingIdentity::class);
    }

    public function vatValidation(): BelongsTo
    {
        return $this->belongsTo(VatValidation::class);
    }

    public function decidedBy(): BelongsTo
    {
        return $this->belongsTo(User::class, 'decided_by');
    }

    /** The invoice row may have been written before its subscription got a customer. */
    public function customer(): ?Customer
    {
        return $this->billingInvoice->customer ?? $this->billingInvoice->subscription?->customer;
    }

    /** What the Owner sees when deciding. A decision about something else is refused. */
    public function seen(): string
    {
        return substr(hash('sha256', json_encode([$this->state, $this->treatment?->value, $this->reasons, $this->billing_identity_id, $this->vat_validation_id])), 0, 16);
    }

    /** Payments whose invoice is not recorded yet. */
    public function scopeToDo(Builder $query): void
    {
        $query->whereNull('recorded_at');
    }

    public function recorded(): bool
    {
        return $this->recorded_at !== null;
    }
}
