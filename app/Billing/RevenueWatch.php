<?php

namespace App\Billing;

use App\Models\BillingInvoice;
use App\Models\BillingReconciliationMarker;
use Carbon\CarbonImmutable;

/** Read-only accounting signal from paid, live subscription invoices. */
final class RevenueWatch
{
    public function unmatchedRefundCount(): int
    {
        return BillingReconciliationMarker::query()->where('kind', BillingReconciliationMarker::KIND_REFUND)
            ->whereNull('billing_invoice_id')->count();
    }

    public function year(int $year): array
    {
        $invoices = BillingInvoice::query()->with('billingIdentity')
            ->where('invoice_status', 'paid')->whereNotNull('subscription_id')->whereNotNull('paid_at')
            ->where('paid_at', '>=', CarbonImmutable::create($year, 1, 1, 0, 0, 0, 'Europe/Budapest')->utc())
            ->where('paid_at', '<', CarbonImmutable::create($year + 1, 1, 1, 0, 0, 0, 'Europe/Budapest')->utc())
            ->whereExists(fn ($q) => $q->selectRaw('1')->from('stripe_webhook_inbox')
                ->whereColumn('stripe_webhook_inbox.object_id', 'billing_invoices.stripe_invoice_id')
                ->where('stripe_webhook_inbox.type', 'invoice.paid')->where('stripe_webhook_inbox.livemode', true))
            ->get();

        $refunds = BillingReconciliationMarker::query()->where('kind', BillingReconciliationMarker::KIND_REFUND)
            ->whereIn('billing_invoice_id', $invoices->pluck('id'))->get()->groupBy('billing_invoice_id');
        $groups = [];
        foreach ($invoices as $invoice) {
            $identity = $invoice->billingIdentity;
            $country = $identity?->country_code ?: 'unknown';
            $type = in_array($identity?->customer_type, ['individual', 'company'], true) ? $identity->customer_type : 'unknown';
            $currency = strtoupper((string) ($invoice->currency ?: 'unknown'));
            $key = "$country|$type|$currency";
            $group = $groups[$key] ??= ['country' => $country, 'buyer_type' => $type, 'currency' => $currency, 'gross' => 0, 'refunds' => 0, 'refund_invoice_count' => 0, 'net' => 0, 'count' => 0];
            $gross = max(0, (int) $invoice->amount_paid - (int) ($invoice->tax_total ?? 0));
            $refundAmount = 0;
            foreach ($refunds->get($invoice->id, collect()) as $refund) {
                if ($refund->currency === $invoice->currency && is_int($refund->amount)) {
                    $refundAmount += $refund->amount;
                }
            }
            if ($refunds->has($invoice->id)) {
                $group['refund_invoice_count']++;
            }
            $group['gross'] += $gross;
            $group['refunds'] += $refundAmount;
            $group['net'] += max(0, $gross - $refundAmount);
            $group['count']++;
            $groups[$key] = $group;
        }

        return array_values($groups);
    }

    public function indicators(int $year): array
    {
        $rows = $this->year($year);
        $previousRows = $this->year($year - 1);
        $aam = 0;
        $euPrivate = 0;
        $foreignAam = false;
        $foreignEu = false;
        $eu = array_flip(config('revenue_watch.eu_countries', []));
        $previousEuPrivate = 0;
        foreach ($previousRows as $row) {
            if ($row['buyer_type'] === 'individual' && $row['country'] !== 'HU' && isset($eu[$row['country']])) {
                if ($row['currency'] === 'HUF') {
                    $previousEuPrivate += $row['net'];
                } else {
                    $foreignEu = true;
                }
            }
        }
        foreach ($rows as $row) {
            $euPrivateSale = $row['buyer_type'] === 'individual' && isset($eu[$row['country']]) && $row['country'] !== 'HU';
            $countAam = $row['country'] === 'HU' || ($euPrivateSale && $previousEuPrivate < (int) config('revenue_watch.eu_private_limit'));
            if ($countAam) {
                if ($row['currency'] === 'HUF') {
                    $aam += $row['net'];
                } else {
                    $foreignAam = true;
                }
            }
            if ($euPrivateSale) {
                if ($row['currency'] === 'HUF') {
                    $euPrivate += $row['net'];
                } else {
                    $foreignEu = true;
                }
            }
        }
        $limit = config("revenue_watch.aam_limits.$year");

        return ['aam' => $this->indicator($aam, is_int($limit) ? $limit : null, $foreignAam),
            'eu_private' => $this->indicator($euPrivate + $previousEuPrivate, (int) config('revenue_watch.eu_private_limit'), $foreignEu)];
    }

    private function indicator(int $amount, ?int $limit, bool $incomplete): array
    {
        $ratio = $limit ? $amount / $limit : null;

        return ['huf' => $amount, 'limit' => $limit, 'incomplete' => $incomplete,
            'level' => $limit === null ? 'not_configured' : ($ratio >= 1 ? 'over' : ($ratio >= .95 ? '95' : ($ratio >= .8 ? '80' : ($ratio >= .6 ? '60' : 'below'))))];
    }
}
