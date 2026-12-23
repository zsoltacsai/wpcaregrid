<?php

namespace App\Invoicing;

use App\Billing\QueueBillingEmail;
use App\Jobs\Invoicing\AssessInvoiceTaxNoteJob;
use App\Models\BillingInvoice;
use App\Models\CustomerBillingIdentity;
use App\Models\InvoiceTaxNote;
use App\Models\User;
use App\Models\VatValidation;
use App\Owner\AdminAudit;
use App\Tax\SwissUid;
use App\Tax\Vat\VatNumberValidator;
use App\Tax\Vat\VatValidationStatus;
use DomainException;
use Illuminate\Support\Carbon;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Str;

/**
 * Tells the Owner, for every paid subscription invoice, what the hand-made invoice must say, or that a person has to decide first
 * (docs/INVOICE_DATA.md). An EU VAT number is asked from VIES again at every payment. Nothing here issues an invoice or touches the
 * subscription: a customer whose number is no longer valid keeps the service.
 */
final class InvoiceTaxNotes
{
    /** A person confirmed these once for the same billing details and the same VIES answer: not asked again. */
    private const CONFIRMABLE = ['name_missing', 'name_differs', 'address_missing', 'address_differs', 'special_territory', 'swiss_register', 'country_changed'];

    public function __construct(private readonly VatNumberValidator $vies, private readonly QueueBillingEmail $emails) {}

    /** Inside the transaction that records the payment. The check itself runs later, on the queue. */
    public function open(BillingInvoice $invoice): ?InvoiceTaxNote
    {
        if ($invoice->invoice_status !== 'paid' || (int) $invoice->amount_paid <= 0) {
            return null;
        }
        $note = InvoiceTaxNote::query()->where('billing_invoice_id', $invoice->id)->first();
        if (! $note) {
            $note = new InvoiceTaxNote;
            // The scheduled run picks it up if the queued job is lost.
            $note->forceFill(['billing_invoice_id' => $invoice->id, 'state' => InvoiceTaxNote::CHECKING, 'next_check_at' => now()->addMinutes(15)])->save();
            AssessInvoiceTaxNoteJob::dispatch($note->id)->afterCommit();
        }

        return $note;
    }

    /** Works the note out. VIES is asked outside any transaction; the result is stored only if nobody changed the note meanwhile. */
    public function assess(InvoiceTaxNote $note): InvoiceTaxNote
    {
        if ($note->state !== InvoiceTaxNote::CHECKING) {
            return $note;
        }
        $result = $this->result($note);

        DB::transaction(function () use ($note, $result) {
            $locked = InvoiceTaxNote::query()->whereKey($note->id)->lockForUpdate()->firstOrFail();
            if ($locked->state !== InvoiceTaxNote::CHECKING) {
                return;
            }
            $locked->forceFill($result)->save();
            if ($locked->state !== InvoiceTaxNote::CHECKING) {
                $this->tellOwner($locked);
            }
        });

        return $note->refresh();
    }

    /** The Owner asks again, for example after the customer corrected the number. An earlier decision about this payment falls away. */
    public function recheck(InvoiceTaxNote $note, User $owner): InvoiceTaxNote
    {
        DB::transaction(function () use ($note) {
            $locked = InvoiceTaxNote::query()->whereKey($note->id)->lockForUpdate()->firstOrFail();
            if ($locked->recorded() || $locked->state === InvoiceTaxNote::CHECKING) {
                throw new DomainException('invoice_data_closed');
            }
            $locked->forceFill(['state' => InvoiceTaxNote::CHECKING, 'decided_by' => null, 'decided_at' => null, 'next_check_at' => now()->addMinutes(15)])->save();
        });
        $note = $this->assess($note->refresh());
        $this->audit($owner, 'billing_tax.invoice_data_rechecked', $note);

        return $note;
    }

    public function decide(InvoiceTaxNote $note, InvoiceTreatment $treatment, User $owner): void
    {
        DB::transaction(function () use ($note, $treatment, $owner) {
            $locked = InvoiceTaxNote::query()->whereKey($note->id)->lockForUpdate()->firstOrFail();
            if ($locked->recorded() || $locked->state !== InvoiceTaxNote::DECISION) {
                throw new DomainException('invoice_data_closed');
            }
            if (! in_array($treatment, $this->choices($locked), true)) {
                throw new DomainException('invoice_data_treatment_refused');
            }
            $locked->forceFill(['state' => InvoiceTaxNote::READY, 'treatment' => $treatment, 'decided_by' => $owner->id, 'decided_at' => now()])->save();
            $this->audit($owner, 'billing_tax.invoice_data_decided', $locked);
        });
        $note->refresh();
    }

    /** @return list<InvoiceTreatment> what a person may choose: reverse charge never without a number VIES confirmed for this payment */
    public function choices(InvoiceTaxNote $note): array
    {
        $eu = in_array($note->country_code, (array) config('foreign_sales.eu_company_countries'), true);

        return array_values(array_filter(InvoiceTreatment::cases(), fn (InvoiceTreatment $treatment) => match ($treatment) {
            InvoiceTreatment::HungarianExempt => config('invoice_tax.seller_vat_exempt') === true && ($eu || $note->country_code === 'HU'),
            InvoiceTreatment::EuReverseCharge => $eu && $note->vatValidation?->status === VatValidationStatus::Valid,
            InvoiceTreatment::OutsideScope => $note->country_code !== null && ! $eu && $note->country_code !== 'HU',
            InvoiceTreatment::Other => true,
        }));
    }

    /** The invoice the Owner issued. It may be corrected later; each time is in the audit log. */
    public function record(InvoiceTaxNote $note, string $number, Carbon $date, ?int $hufAmount, User $owner): void
    {
        DB::transaction(function () use ($note, $number, $date, $hufAmount, $owner) {
            $locked = InvoiceTaxNote::query()->whereKey($note->id)->lockForUpdate()->firstOrFail();
            if ($locked->state !== InvoiceTaxNote::READY) {
                throw new DomainException('invoice_data_not_ready');
            }
            $locked->forceFill(['invoice_number' => $number, 'invoice_date' => $date->toDateString(), 'huf_amount' => $hufAmount, 'recorded_at' => $locked->recorded_at ?? now()])->save();
            $this->audit($owner, 'billing_tax.invoice_data_recorded', $locked, ['invoice_number' => $number, 'invoice_date' => $date->toDateString()]);
        });
        $note->refresh();
    }

    /** @return array<string, mixed> the columns the check fills */
    private function result(InvoiceTaxNote $note): array
    {
        $invoice = $note->billingInvoice;
        $ordered = $invoice->billingIdentity ?? $invoice->subscription?->billingIdentity;
        // The invoice carries the details that are valid now, not those of the first order.
        $identity = $invoice->customer?->latestBillingIdentity() ?? $ordered;
        $old = $note->created_at->lte(now()->subHours((int) config('invoice_tax.vat_check_give_up_hours')));
        $empty = ['billing_identity_id' => $identity?->id, 'vat_validation_id' => null, 'country_code' => $identity ? strtoupper((string) $identity->country_code) : null,
            'treatment' => null, 'reasons' => [], 'same_as_note_id' => null, 'next_check_at' => null];
        $wait = [...$empty, 'state' => InvoiceTaxNote::CHECKING, 'next_check_at' => now()->addHour()];
        $ask = fn (string ...$reasons): array => [...$empty, 'state' => InvoiceTaxNote::DECISION, 'reasons' => array_values($reasons)];

        if (! $identity) {
            return $ask('billing_details_missing');
        }
        $country = $empty['country_code'];
        $reasons = $ordered && strtoupper((string) $ordered->country_code) !== $country ? ['country_changed'] : [];
        if ($country === 'HU') {
            return config('invoice_tax.seller_vat_exempt') === true
                ? $this->outcome($note, [...$empty, 'treatment' => InvoiceTreatment::HungarianExempt], $reasons)
                : $ask('seller_not_exempt', ...$reasons);
        }

        $eu = in_array($country, (array) config('foreign_sales.eu_company_countries'), true);
        if (! $eu && ! in_array($country, (array) config('foreign_sales.swiss_company_countries'), true)) {
            return $ask('country_not_on_sale', ...$reasons);
        }
        if ($identity->customer_type !== 'company') {
            return $ask('private_buyer_abroad', ...$reasons);
        }
        if (! $eu) {
            return SwissUid::normalize($identity->tax_identifier) === null
                ? $ask('swiss_uid_invalid', ...$reasons)
                : $this->outcome($note, [...$empty, 'treatment' => InvoiceTreatment::OutsideScope], [...$reasons, 'swiss_register']);
        }

        $pattern = config('invoice_tax.special_territories.'.$country);
        if ($pattern && preg_match($pattern, preg_replace('/\D/', '', (string) $identity->postal_code) ?? '') === 1) {
            $reasons[] = 'special_territory';
        }
        $check = $this->vies->validate($country, (string) $identity->tax_identifier, $identity, forceRefresh: true);
        $empty['vat_validation_id'] = $check->evidenceId;
        if (in_array($check->status, [VatValidationStatus::Invalid, VatValidationStatus::Malformed], true)) {
            return [...$empty, 'state' => InvoiceTaxNote::DECISION, 'reasons' => ['vat_number_invalid', ...$reasons]];
        }
        if ($check->status !== VatValidationStatus::Valid) {
            return $old ? [...$empty, 'state' => InvoiceTaxNote::DECISION, 'reasons' => ['vat_check_unavailable', ...$reasons]] : [...$wait, 'vat_validation_id' => $check->evidenceId];
        }

        return $this->outcome($note, [...$empty, 'treatment' => InvoiceTreatment::EuReverseCharge], [...$reasons, ...$this->differences(VatValidation::query()->findOrFail($check->evidenceId), $identity)]);
    }

    /**
     * @param  array<string, mixed>  $columns
     * @param  list<string>  $reasons
     * @return array<string, mixed>
     */
    private function outcome(InvoiceTaxNote $note, array $columns, array $reasons): array
    {
        if ($reasons === []) {
            return [...$columns, 'state' => InvoiceTaxNote::READY];
        }
        $earlier = $this->sameDecision($note, $columns, $reasons);

        return [...$columns, 'reasons' => $reasons, 'state' => $earlier ? InvoiceTaxNote::READY : InvoiceTaxNote::DECISION, 'same_as_note_id' => $earlier?->id];
    }

    /**
     * @param  array<string, mixed>  $columns
     * @param  list<string>  $reasons
     */
    private function sameDecision(InvoiceTaxNote $note, array $columns, array $reasons): ?InvoiceTaxNote
    {
        if (array_diff($reasons, self::CONFIRMABLE) !== []) {
            return null;
        }
        // The last decision about these billing details; an older one that was decided differently later does not count.
        $earlier = InvoiceTaxNote::query()->where('billing_identity_id', $columns['billing_identity_id'])->whereNotNull('decided_at')
            ->whereKeyNot($note->id)->latest('decided_at')->latest('id')->first();
        if (! $earlier || $earlier->treatment !== $columns['treatment'] || array_diff($reasons, (array) $earlier->reasons) !== []) {
            return null;
        }
        $now = $columns['vat_validation_id'] ? VatValidation::query()->find($columns['vat_validation_id']) : null;
        $then = $earlier->vatValidation;

        return $now?->vat_identifier_hash === $then?->vat_identifier_hash && $now?->provider_name === $then?->provider_name && $now?->provider_address === $then?->provider_address
            ? $earlier : null;
    }

    /** @return list<string> */
    private function differences(VatValidation $check, CustomerBillingIdentity $identity): array
    {
        // Both ways registers write accents: "Müller" is "Muller" or "Mueller".
        $plain = static fn (?string $text): array => array_map(fn (string $language) => preg_replace('/[^a-z0-9]/', '', Str::lower(Str::ascii((string) $text, $language))) ?? '', ['en', 'de']);
        $reasons = [];
        if (! filled($check->provider_name)) {
            $reasons[] = 'name_missing';
        } elseif (array_filter(array_intersect($plain($check->provider_name), $plain($identity->company_name ?: $identity->legal_name))) === []) {
            $reasons[] = 'name_differs';
        }
        if (! filled($check->provider_address)) {
            $reasons[] = 'address_missing';
        } else {
            // Registers write addresses in their own way, so only the postal code and the city are compared.
            $addresses = $plain($check->provider_address);
            $holds = fn (?string $part): bool => collect($plain($part))->contains(fn (string $text) => $text !== '' && collect($addresses)->contains(fn (string $address) => str_contains($address, $text)));
            if (! $holds($identity->postal_code) || ! $holds($identity->city)) {
                $reasons[] = 'address_differs';
            }
        }

        return $reasons;
    }

    /** The one notice of a payment, sent once its invoice data is known. */
    private function tellOwner(InvoiceTaxNote $note): void
    {
        $invoice = $note->billingInvoice;
        if ($note->state === InvoiceTaxNote::DECISION) {
            $this->audit(null, 'billing_tax.invoice_data_stopped', $note);
        }
        if (config('mail.notices.owner_payment') === true && $invoice->customer && $invoice->subscription) {
            $this->emails->enqueue('invoice:'.$invoice->stripe_invoice_id.':owner-payment-received', 'owner_payment_received', $invoice->customer, $invoice->subscription, $invoice);
        }
    }

    /** @param array<string, scalar|null> $data */
    private function audit(?User $owner, string $event, InvoiceTaxNote $note, array $data = []): void
    {
        AdminAudit::record($owner, $event, 'invoice_tax_note', $note->uuid, ['state' => $note->state, 'treatment' => $note->treatment?->value, 'reasons' => array_values((array) $note->reasons), ...$data]);
    }
}
