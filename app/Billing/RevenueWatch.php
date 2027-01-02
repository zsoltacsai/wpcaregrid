<?php

namespace App\Billing;

use App\Connector\HealthStatus;
use App\Invoicing\InvoiceTreatment;
use App\Models\BillingInvoice;
use App\Models\BillingReconciliationMarker;
use App\Models\InvoiceTaxNote;
use App\Models\RecoveryOffer;
use Closure;
use Illuminate\Support\Carbon;
use Illuminate\Support\Collection;

/**
 * Income of a calendar year against the two limits the accountant named (docs/REVENUE_WATCH.md). Read only, a signal for a person: it knows
 * only what was paid here, by the time of the payment. Built on the invoice data of each payment, which is kept for 8 years.
 */
final class RevenueWatch
{
    /** @return array{groups: list<array<string, mixed>>, exemption: array<string, mixed>, eu_private: array<string, mixed>, without_note: int} amounts in hundredths, huf in forints */
    public function year(int $year): array
    {
        $groups = [];
        foreach ($this->payments($year) as $payment) {
            $key = implode('|', [$payment['country'], $payment['buyer'], $payment['currency'], (int) $payment['exemption'], (int) $payment['eu_private']]);
            $group = $groups[$key] ?? ['count' => 0, 'paid' => 0, 'refunded' => 0, 'huf' => 0, 'huf_unknown' => 0, 'huf_overdue' => 0] + $payment;
            $group['count']++;
            $group['paid'] += $payment['amount'];
            $group['refunded'] += $payment['refund'];
            $group['huf'] += $payment['forints'] ?? 0;
            $group['huf_unknown'] += (int) ($payment['forints'] === null);
            $group['huf_overdue'] += (int) ($payment['forints'] === null && $payment['overdue']);
            unset($group['amount'], $group['refund'], $group['forints'], $group['overdue']);
            $groups[$key] = $group;
        }
        ksort($groups);
        $groups = array_values($groups);
        // Paid, but without invoice data: in neither total. Given a few days like an invoice.
        $without = BillingInvoice::query()->where('invoice_status', 'paid')->where('amount_paid', '>', 0)->where($this->within($year))->where('paid_at', '<=', $this->due())
            ->whereNotExists(fn ($query) => $query->selectRaw('1')->from('invoice_tax_notes')->whereColumn('invoice_tax_notes.billing_invoice_id', 'billing_invoices.id'))->count();

        return ['groups' => $groups, 'without_note' => $without,
            'exemption' => $this->indicator($groups, 'exemption', config("revenue_watch.exemption_limits.{$year}"), $without),
            'eu_private' => $this->indicator($groups, 'eu_private', config('revenue_watch.eu_private_limit'), $without)];
    }

    /**
     * For the system page: a reached share wins, then anything that keeps it from being known. Last year counts too, so nothing disappears at New Year.
     *
     * @return array{status: HealthStatus, causes: list<array{year: int, limit: string, attention: bool}>}
     */
    public function status(int $year): array
    {
        $causes = [];
        foreach ([$year, $year - 1] as $asked) {
            $data = $this->year($asked);
            foreach (['exemption', 'eu_private'] as $limit) {
                $indicator = $data[$limit];
                if ($asked !== $year && $limit === 'exemption' && $indicator['limit'] === null) {
                    continue; // years before the first configured one are not asked for
                }
                if ($indicator['attention'] || ! $indicator['known']) {
                    $causes[] = ['year' => $asked, 'limit' => $limit, 'attention' => $indicator['attention']];
                }
            }
        }

        return ['causes' => $causes, 'status' => match (true) {
            in_array(true, array_column($causes, 'attention'), true) => HealthStatus::Attention,
            $causes !== [] => HealthStatus::Unknown,
            default => HealthStatus::Healthy,
        }];
    }

    /**
     * Is the income from private EU buyers surely under the warning share, this year and last year? A payment without a recorded forint total
     * counts at a deliberately high rate, and one that is not assessed yet counts as private: the payment being assessed is among them, and of
     * two at the same time the later one sees both. When anything is not known: no.
     */
    public function euPrivateSurelyBelowLimit(int $year): bool
    {
        return array_all([$year, $year - 1], function (int $asked): bool {
            $limit = $this->year($asked)['eu_private'];
            if (! $limit['known'] || $limit['attention']) {
                return false;
            }
            $most = 0;
            foreach ($this->payments($asked) as $payment) {
                if (! $payment['eu_private'] && ! ($payment['country'] === '?' && $payment['currency'] !== 'HUF')) {
                    continue;
                }
                $rate = config('revenue_watch.cautious_huf_rates.'.$payment['currency']);
                if ($payment['forints'] === null && ! is_int($rate)) {
                    return false;
                }
                $most += $payment['forints'] ?? intdiv(($payment['amount'] - $payment['refund']) * $rate + 99, 100);
            }

            return $most * 100 < $limit['limit'] * (int) config('revenue_watch.attention_percent');
        });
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
     * @return array{huf: int, limit: ?int, percent: ?int, unknown: int, attention: bool, known: bool}
     */
    private function indicator(array $groups, string $counts, mixed $limit, int $without): array
    {
        $groups = array_filter($groups, fn (array $group) => $group[$counts]);
        $limit = is_int($limit) && $limit > 0 ? $limit : null;
        $huf = array_sum(array_column($groups, 'huf'));
        $percent = $limit ? intdiv($huf * 100, $limit) : null;

        return ['huf' => $huf, 'limit' => $limit, 'percent' => $percent, 'unknown' => array_sum(array_column($groups, 'huf_unknown')),
            'attention' => $percent !== null && $percent >= (int) config('revenue_watch.attention_percent'),
            'known' => $limit !== null && $without === 0 && array_sum(array_column($groups, 'huf_overdue')) === 0];
    }

    /** Payments before this should have a recorded invoice. */
    private function due(): Carbon
    {
        return now()->subDays((int) config('revenue_watch.invoice_days'));
    }

    /** Payment times are stored in UTC; the year is the Hungarian one. */
    private function within(int $year): Closure
    {
        [$from, $to] = [Carbon::create($year, 1, 1, 0, 0, 0, 'Europe/Budapest')->utc(), Carbon::create($year + 1, 1, 1, 0, 0, 0, 'Europe/Budapest')->utc()];

        return fn ($query) => $query->where('paid_at', '>=', $from)->where('paid_at', '<', $to);
    }

    /** @return Collection<int, array<string, mixed>> */
    private function payments(int $year): Collection
    {
        $within = $this->within($year);
        $notes = InvoiceTaxNote::query()->whereHas('billingInvoice', $within)->with(['billingInvoice', 'billingIdentity'])->get();
        $offers = RecoveryOffer::query()->whereNotNull('paid_at')->where($within)->with('customer')->get();
        $refunds = BillingReconciliationMarker::query()->where('kind', BillingReconciliationMarker::KIND_REFUND);
        $byInvoice = (clone $refunds)->whereIn('billing_invoice_id', $notes->pluck('billing_invoice_id'))->get()->groupBy('billing_invoice_id');
        $byIntent = (clone $refunds)->whereNull('billing_invoice_id')->whereIn('stripe_payment_intent_id', $offers->pluck('stripe_payment_intent_id')->filter())->get()->groupBy('stripe_payment_intent_id');

        return $notes->toBase()->map(fn (InvoiceTaxNote $note) => $this->payment(
            $note->country_code, $note->billingIdentity?->customer_type, $note->treatment, (int) $note->billingInvoice->amount_paid,
            (string) $note->billingInvoice->currency, $note->huf_amount, $byInvoice->get($note->billing_invoice_id), $note->billingInvoice->paid_at,
        ))->concat($offers->toBase()->map(fn (RecoveryOffer $offer) => $this->payment(
            // Offers are sold to Hungarian customers only.
            'HU', $offer->customer?->customer_type, InvoiceTreatment::HungarianExempt, (int) ($offer->paid_amount ?? $offer->amount),
            (string) $offer->currency, null, $offer->stripe_payment_intent_id ? $byIntent->get($offer->stripe_payment_intent_id) : null, $offer->paid_at,
        )));
    }

    /** @return array<string, mixed> */
    private function payment(?string $country, ?string $buyer, ?InvoiceTreatment $treatment, int $amount, string $currency, ?int $hufOnInvoice, ?Collection $refunds, Carbon $paidAt): array
    {
        // Stripe reports the whole refunded amount of a charge each time, one marker per charge.
        $refund = min($amount, (int) $refunds?->where('currency', $currency)->sum('amount'));
        $forints = $currency === 'HUF' ? intdiv($amount + 50, 100) : $hufOnInvoice;
        $otherEu = in_array($country, (array) config('foreign_sales.eu_company_countries'), true);
        // Only a company invoiced with reverse charge is surely not a private sale; everything else counts until it is.
        $euPrivate = $otherEu && ($buyer !== 'company' || $treatment !== InvoiceTreatment::EuReverseCharge);

        return [
            'country' => $country ?? '?', 'buyer' => in_array($buyer, ['individual', 'company'], true) ? $buyer : 'unknown', 'currency' => $currency,
            'amount' => $amount, 'refund' => $refund,
            'forints' => $forints === null || $amount === 0 ? $forints : (int) round($forints * ($amount - $refund) / $amount),
            'overdue' => $paidAt->lte($this->due()),
            'exemption' => $country === 'HU' || $country === null || $euPrivate, 'eu_private' => $euPrivate,
        ];
    }
}
