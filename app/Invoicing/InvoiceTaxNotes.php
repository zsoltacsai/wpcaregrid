<?php

namespace App\Invoicing;

use App\Billing\QueueBillingEmail;
use App\Billing\RevenueWatch;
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
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Str;
use Throwable;

/**
 * Tells the Owner, for every paid subscription invoice, what the hand-made invoice must say, or that a person has to decide first
 * (docs/INVOICE_DATA.md). An EU VAT number is asked from VIES again at every payment. Nothing here issues an invoice or touches the
 * subscription: a customer whose number is no longer valid keeps the service.
 */
final class InvoiceTaxNotes
{
    /** A person confirmed these once for the same billing details and the same VIES answer: not asked again. */
    private const CONFIRMABLE = ['name_missing', 'name_differs', 'address_missing', 'address_differs', 'special_territory', 'swiss_register', 'country_changed', 'private_or_business'];

    public function __construct(private readonly VatNumberValidator $vies, private readonly QueueBillingEmail $emails, private readonly RevenueWatch $revenue) {}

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

    /** Payments whose event could not open a note, for example because it arrived before the subscription. */
    public function openMissing(int $days = 30): int
    {
        $invoices = BillingInvoice::query()->where('invoice_status', 'paid')->where('amount_paid', '>', 0)
            ->whereBetween('paid_at', [now()->subDays($days), now()->subMinutes(15)])
            ->whereNotExists(fn ($query) => $query->selectRaw('1')->from('invoice_tax_notes')->whereColumn('invoice_tax_notes.billing_invoice_id', 'billing_invoices.id'))
            ->orderBy('id')->limit(50)->pluck('id');
        $invoices->each(fn (int $id) => DB::transaction(fn () => $this->open(BillingInvoice::query()->lockForUpdate()->findOrFail($id))));

        return $invoices->count();
    }

    /** Works the note out. VIES is asked outside any transaction; the result is stored only if nobody changed the note meanwhile. */
    public function assess(InvoiceTaxNote $note, bool $tell = true): InvoiceTaxNote
    {
        if ($note->state !== InvoiceTaxNote::CHECKING) {
            return $note;
        }
        try {
            $result = $this->result($note);
        } catch (Throwable $e) {
            report($e);
            $result = $this->old($note)
                ? ['state' => InvoiceTaxNote::DECISION, 'treatment' => null, 'reasons' => ['check_failed'], 'vat_validation_id' => null, 'same_as_note_id' => null, 'next_check_at' => null]
                : ['next_check_at' => now()->addHour()];
        }

        DB::transaction(function () use ($note, $result, $tell) {
            $locked = InvoiceTaxNote::query()->whereKey($note->id)->lockForUpdate()->firstOrFail();
            if ($locked->state !== InvoiceTaxNote::CHECKING) {
                return;
            }
            $locked->forceFill($result)->save();
            if ($locked->state !== InvoiceTaxNote::CHECKING) {
                $this->tellOwner($locked, $tell);
            }
        });

        return $note->refresh();
    }

    /** The Owner asks again, for example after the customer corrected the number. Its decision falls away, and no earlier one is used instead. */
    public function recheck(InvoiceTaxNote $note, User $owner): InvoiceTaxNote
    {
        DB::transaction(function () use ($note) {
            $locked = InvoiceTaxNote::query()->whereKey($note->id)->lockForUpdate()->firstOrFail();
            if ($locked->recorded() || $locked->state === InvoiceTaxNote::CHECKING) {
                throw new DomainException('invoice_data_closed');
            }
            $locked->forceFill(['state' => InvoiceTaxNote::CHECKING, 'decided_by' => null, 'decided_at' => null, 'reopened_at' => now(), 'next_check_at' => now()->addMinutes(15)])->save();
        });
        $note = $this->assess($note->refresh(), tell: false); // the Owner sees the answer on the page
        $this->audit($owner, 'billing_tax.invoice_data_rechecked', $note);

        return $note;
    }

    /** Also changes what is ready or already invoiced (after a corrected invoice): the last decision is the one later payments follow. */
    public function decide(InvoiceTaxNote $note, InvoiceTreatment $treatment, string $seen, User $owner): void
    {
        DB::transaction(function () use ($note, $treatment, $seen, $owner) {
            $locked = InvoiceTaxNote::query()->whereKey($note->id)->lockForUpdate()->firstOrFail();
            if ($locked->state === InvoiceTaxNote::CHECKING) {
                throw new DomainException('invoice_data_closed');
            }
            if (! hash_equals($locked->seen(), $seen)) {
                throw new DomainException('invoice_data_changed');
            }
            if (! in_array($treatment, $this->choices($locked), true)) {
                throw new DomainException('invoice_data_treatment_refused');
            }
            $before = $locked->state === InvoiceTaxNote::READY ? $locked->treatment?->value : null;
            $locked->forceFill(['state' => InvoiceTaxNote::READY, 'treatment' => $treatment, 'same_as_note_id' => null, 'decided_by' => $owner->id, 'decided_at' => now()])->save();
            $this->audit($owner, 'billing_tax.invoice_data_decided', $locked, ['treatment_before' => $before]);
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
        $identity = $note->customer()?->latestBillingIdentity() ?? $ordered;
        $empty = ['billing_identity_id' => $identity?->id, 'vat_validation_id' => null, 'country_code' => $identity ? strtoupper((string) $identity->country_code) : null,
            'treatment' => null, 'reasons' => [], 'same_as_note_id' => null, 'next_check_at' => null];
        $wait = [...$empty, 'state' => InvoiceTaxNote::CHECKING, 'next_check_at' => now()->addHour()];
        $ask = fn (string ...$reasons): array => [...$empty, 'state' => InvoiceTaxNote::DECISION, 'reasons' => array_values($reasons)];

        if (! $identity) {
            return $ask('billing_details_missing');
        }
        $country = $empty['country_code'];
        $reasons = $ordered && strtoupper((string) $ordered->country_code) !== $country ? ['country_changed'] : [];
        if (array_filter([$identity->address_line1, $identity->postal_code, $identity->city], fn (?string $part) => ! filled($part)) !== []) {
            $reasons[] = 'address_incomplete';
        }
        if ($country === 'HU') {
            return config('invoice_tax.seller_vat_exempt') === true
                ? $this->outcome($note, [...$empty, 'treatment' => InvoiceTreatment::HungarianExempt], $reasons)
                : $ask('seller_not_exempt', ...$reasons);
        }

        $eu = in_array($country, (array) config('foreign_sales.eu_company_countries'), true);
        if (! $eu && ! in_array($country, (array) config('foreign_sales.swiss_company_countries'), true)) {
            return $ask('country_not_on_sale', ...$reasons);
        }
        if ($identity->customer_type !== 'company' && ! $eu) {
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
        if ($identity->customer_type !== 'company') {
            if (filled($identity->tax_identifier) || ($ordered && $ordered->customer_type !== $identity->customer_type)) {
                $reasons[] = 'private_or_business';
            }

            // Under the common EU limit the place of supply is Hungary, so the exemption applies. Near the limit a person decides each time.
            return match (true) {
                config('invoice_tax.seller_vat_exempt') !== true => $ask('seller_not_exempt', ...$reasons),
                ! $this->revenue->euPrivateSurelyBelowLimit((int) ($invoice->paid_at ?? now())->copy()->setTimezone('Europe/Budapest')->year) => $ask('eu_private_limit', ...$reasons),
                default => $this->outcome($note, [...$empty, 'treatment' => InvoiceTreatment::HungarianExempt], $reasons),
            };
        }
        $check = $this->vies->validate($country, (string) $identity->tax_identifier, $identity, forceRefresh: true);
        $empty['vat_validation_id'] = $check->evidenceId;
        if (in_array($check->status, [VatValidationStatus::Invalid, VatValidationStatus::Malformed], true)) {
            return [...$empty, 'state' => InvoiceTaxNote::DECISION, 'reasons' => ['vat_number_invalid', ...$reasons]];
        }
        if ($check->status !== VatValidationStatus::Valid) {
            return $this->old($note) ? [...$empty, 'state' => InvoiceTaxNote::DECISION, 'reasons' => ['vat_check_unavailable', ...$reasons]] : [...$wait, 'vat_validation_id' => $check->evidenceId];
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
        $last = $this->lastDecision($note, $columns['billing_identity_id']);
        if ($last && ! $last->decided_at) {
            $reasons = ['decision_open', ...$reasons];
        } elseif ($last && $last->treatment !== $columns['treatment']) {
            $reasons = ['decided_differently', ...$reasons];
        }
        $same = $reasons !== [] && $note->reopened_at === null && $last?->decided_at && $this->covers($last, $columns, $reasons);

        return [...$columns, 'reasons' => $reasons, 'state' => $reasons === [] || $same ? InvoiceTaxNote::READY : InvoiceTaxNote::DECISION, 'same_as_note_id' => $same ? $last->id : null];
    }

    /** The last decision about these billing details, or the note a person opened again after it and has not decided yet. */
    private function lastDecision(InvoiceTaxNote $note, int $identityId): ?InvoiceTaxNote
    {
        return InvoiceTaxNote::query()->where('billing_identity_id', $identityId)->whereKeyNot($note->id)
            ->where(fn ($query) => $query->whereNotNull('decided_at')
                ->orWhere(fn ($open) => $open->whereNotNull('reopened_at')->where('state', '<>', InvoiceTaxNote::READY)))
            ->orderByRaw('coalesce(decided_at, reopened_at) desc')->latest('id')->first();
    }

    /**
     * @param  array<string, mixed>  $columns
     * @param  list<string>  $reasons
     */
    private function covers(InvoiceTaxNote $earlier, array $columns, array $reasons): bool
    {
        if (array_diff($reasons, self::CONFIRMABLE) !== [] || array_diff($reasons, (array) $earlier->reasons) !== []) {
            return false;
        }
        $now = $columns['vat_validation_id'] ? VatValidation::query()->find($columns['vat_validation_id']) : null;
        $then = $earlier->vatValidation;

        return $now?->vat_identifier_hash === $then?->vat_identifier_hash && $now?->provider_name === $then?->provider_name && $now?->provider_address === $then?->provider_address;
    }

    /** Not known for so long that a person has to look. */
    private function old(InvoiceTaxNote $note): bool
    {
        return $note->created_at->lte(now()->subHours((int) config('invoice_tax.vat_check_give_up_hours')));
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
            // Registers write addresses in their own way, so only the postal code and the city are compared, each as a whole.
            $words = static fn (?string $text): array => array_map(fn (string $language) => trim(preg_replace('/[^a-z0-9]+/', ' ', Str::lower(Str::ascii((string) $text, $language))) ?? ''), ['en', 'de']);
            $addresses = $words($check->provider_address);
            $holds = fn (?string $part, bool $code = false): bool => collect($words($part))->contains(function (string $text) use ($addresses, $code) {
                // "1234 AB" and "1234AB" are the same postal code; four digits are never written apart.
                $short = str_replace(' ', '', $text);
                $pattern = $code && preg_match('/^\d{4}$/', $short) !== 1 ? implode(' ?', str_split($short)) : $text;

                return $text !== '' && collect($addresses)->contains(fn (string $address) => preg_match('/(?<![a-z0-9])'.$pattern.'(?![a-z0-9])/', $address) === 1);
            });
            if (! $holds($identity->postal_code, code: true) || ! $holds($identity->city)) {
                $reasons[] = 'address_differs';
            }
        }

        return $reasons;
    }

    /** One notice of a payment, sent once its invoice data is known; one more when a check the Owner asked for ends later. */
    private function tellOwner(InvoiceTaxNote $note, bool $mail): void
    {
        $invoice = $note->billingInvoice;
        if ($note->state === InvoiceTaxNote::DECISION) {
            $this->audit(null, 'billing_tax.invoice_data_stopped', $note);
        }
        if (! $mail || config('mail.notices.owner_payment') !== true) {
            return;
        }
        if (! $note->customer() || ! $invoice->subscription) {
            Log::warning('A payment without a customer or subscription: its invoice data is only on the Owner page.', ['invoice_tax_note' => $note->uuid]);

            return;
        }
        $this->emails->enqueue('invoice:'.$invoice->stripe_invoice_id.':owner-payment-received'.($note->reopened_at ? ':'.$note->reopened_at->timestamp : ''),
            'owner_payment_received', $note->customer(), $invoice->subscription, $invoice);
    }

    /** @param array<string, scalar|null> $data */
    private function audit(?User $owner, string $event, InvoiceTaxNote $note, array $data = []): void
    {
        AdminAudit::record($owner, $event, 'invoice_tax_note', $note->uuid, ['state' => $note->state, 'treatment' => $note->treatment?->value, 'reasons' => array_values((array) $note->reasons), ...$data]);
    }
}
