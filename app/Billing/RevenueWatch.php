<?php

namespace App\Billing;

use App\Invoicing\InvoiceTreatment;
use App\Models\BillingReconciliationMarker;
use App\Models\InvoiceTaxNote;
use App\Models\RecoveryOffer;
use Illuminate\Support\Carbon;
use Illuminate\Support\Collection;

/**
 * Income of a calendar year against the two limits the accountant named (docs/REVENUE_WATCH.md). Read only, a signal for a person: it knows
 * only what was paid here, by the time of the payment. Built on the invoice data of each payment, which is kept for 8 years.
 */
final class RevenueWatch
{
    /** @return list<array{country: string, buyer: string, currency: string, count: int, paid: int, refunded: int, huf: int, huf_unknown: int, exemption: bool, eu_private: bool}> amounts in hundredths, huf in forints */
    public function groups(int $year): array
    {
        $groups = [];
        foreach ($this->payments($year) as $payment) {
            $key = implode('|', [$payment['country'], $payment['buyer'], $payment['currency'], (int) $payment['exemption'], (int) $payment['eu_private']]);
            $group = $groups[$key] ?? ['count' => 0, 'paid' => 0, 'refunded' => 0, 'huf' => 0, 'huf_unknown' => 0] + $payment;
            $group['count']++;
            $group['paid'] += $payment['amount'];
            $group['refunded'] += $payment['refund'];
            if ($payment['forints'] === null) {
                $group['huf_unknown']++;
            } else {
                $group['huf'] += $payment['forints'];
            }
            unset($group['amount'], $group['refund'], $group['forints']);
            $groups[$key] = $group;
        }
        ksort($groups);

        return array_values($groups);
    }

    /** @return array{exemption: array<string, mixed>, eu_private: array<string, mixed>} */
    public function indicators(int $year): array
    {
        $limit = config("revenue_watch.exemption_limits.{$year}");

        return [
            'exemption' => $this->indicator($this->groups($year), 'exemption', is_int($limit) ? $limit : null),
            'eu_private' => $this->indicator($this->groups($year), 'eu_private', (int) config('revenue_watch.eu_private_limit')),
        ];
    }

    /** Has this year, or last year for the EU limit, which counts both, reached the share that needs a person? */
    public function needsAttention(int $year): bool
    {
        $now = $this->indicators($year);

        return $now['exemption']['attention'] || $now['eu_private']['attention'] || $this->indicators($year - 1)['eu_private']['attention'];
    }

    /** Refunds that could not be tied to a payment: their amount is missing from the totals above. */
    public function unlinkedRefunds(): int
    {
        return BillingReconciliationMarker::query()->where('kind', BillingReconciliationMarker::KIND_REFUND)->whereNull('billing_invoice_id')
            ->whereNotExists(fn ($query) => $query->selectRaw('1')->from('recovery_offers')->whereColumn('recovery_offers.stripe_payment_intent_id', 'billing_reconciliation_markers.stripe_payment_intent_id'))
            ->count();
    }

    /**
     * @param  list<array<string, mixed>>  $groups
     * @return array{huf: int, limit: ?int, percent: ?int, unknown: int, attention: bool}
     */
    private function indicator(array $groups, string $counts, ?int $limit): array
    {
        $groups = array_filter($groups, fn (array $group) => $group[$counts]);
        $huf = array_sum(array_column($groups, 'huf'));
        $percent = $limit ? intdiv($huf * 100, $limit) : null;

        return ['huf' => $huf, 'limit' => $limit, 'percent' => $percent, 'unknown' => array_sum(array_column($groups, 'huf_unknown')),
            'attention' => $percent !== null && $percent >= (int) config('revenue_watch.attention_percent')];
    }

    /** @return Collection<int, array<string, mixed>> */
    private function payments(int $year): Collection
    {
        // Payment times are stored in UTC; the year is the Hungarian one.
        $range = [Carbon::create($year, 1, 1, 0, 0, 0, 'Europe/Budapest')->utc(), Carbon::create($year + 1, 1, 1, 0, 0, 0, 'Europe/Budapest')->utc()];
        $within = fn ($query) => $query->where('paid_at', '>=', $range[0])->where('paid_at', '<', $range[1]);

        $notes = InvoiceTaxNote::query()->whereHas('billingInvoice', $within)->with(['billingInvoice', 'billingIdentity'])->get();
        $offers = RecoveryOffer::query()->whereNotNull('paid_at')->where($within)->with('customer')->get();
        $refunds = BillingReconciliationMarker::query()->where('kind', BillingReconciliationMarker::KIND_REFUND);
        $byInvoice = (clone $refunds)->whereIn('billing_invoice_id', $notes->pluck('billing_invoice_id'))->get()->groupBy('billing_invoice_id');
        $byIntent = (clone $refunds)->whereNull('billing_invoice_id')->whereIn('stripe_payment_intent_id', $offers->pluck('stripe_payment_intent_id')->filter())->get()->groupBy('stripe_payment_intent_id');

        return $notes->toBase()->map(fn (InvoiceTaxNote $note) => $this->payment(
            $note->country_code, $note->billingIdentity?->customer_type, $note->treatment, (int) $note->billingInvoice->amount_paid,
            (string) $note->billingInvoice->currency, $note->huf_amount, $byInvoice->get($note->billing_invoice_id),
        ))->concat($offers->toBase()->map(fn (RecoveryOffer $offer) => $this->payment(
            // Offers are sold to Hungarian customers only.
            'HU', $offer->customer?->customer_type, InvoiceTreatment::HungarianExempt, (int) ($offer->paid_amount ?? $offer->amount),
            (string) $offer->currency, null, $offer->stripe_payment_intent_id ? $byIntent->get($offer->stripe_payment_intent_id) : null,
        )));
    }

    /** @return array<string, mixed> */
    private function payment(?string $country, ?string $buyer, ?InvoiceTreatment $treatment, int $amount, string $currency, ?int $hufOnInvoice, ?Collection $refunds): array
    {
        // Stripe reports the whole refunded amount of a charge each time, one marker per charge.
        $refund = min($amount, (int) $refunds?->where('currency', $currency)->sum('amount'));
        $forints = $currency === 'HUF' ? intdiv($amount + 50, 100) : $hufOnInvoice;
        $otherEu = in_array($country, (array) config('foreign_sales.eu_company_countries'), true);
        // A company without a valid VAT number that is invoiced as exempt is treated as a private buyer.
        $euPrivate = $otherEu && ($buyer !== 'company' || $treatment === InvoiceTreatment::HungarianExempt);

        return [
            'country' => $country ?? '?', 'buyer' => in_array($buyer, ['individual', 'company'], true) ? $buyer : 'unknown', 'currency' => $currency,
            'amount' => $amount, 'refund' => $refund,
            'forints' => $forints === null || $amount === 0 ? $forints : (int) round($forints * ($amount - $refund) / $amount),
            'exemption' => $country === 'HU' || $country === null || $euPrivate, 'eu_private' => $euPrivate,
        ];
    }
}
