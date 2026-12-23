<?php

namespace App\Invoicing;

use App\Models\BillingReconciliationMarker;
use App\Models\InvoiceTaxNote;
use Illuminate\Database\Eloquent\Builder;
use Illuminate\Database\Eloquent\Collection;
use Illuminate\Support\Carbon;
use Illuminate\Support\Collection as SupportCollection;

/** The month's reverse-charge invoices for the A60 summary report, by invoice date (docs/INVOICE_DATA.md). The accountant files it. */
final class EuSalesList
{
    /** The month whose report is due by the 20th. */
    public static function dueMonth(): Carbon
    {
        return Carbon::now('Europe/Budapest')->startOfMonth()->subMonth();
    }

    /** @return Collection<int, InvoiceTaxNote> */
    public function invoices(Carbon $month): Collection
    {
        return $this->euNotes()->whereNotNull('recorded_at')
            ->whereBetween('invoice_date', [$month->copy()->startOfMonth()->toDateString(), $month->copy()->endOfMonth()->toDateString()])
            ->with(['billingInvoice', 'billingIdentity', 'vatValidation'])->orderBy('invoice_date')->orderBy('id')->get();
    }

    /** Payments up to the end of the month that belong or may belong to the list but have no recorded invoice. */
    public function missing(Carbon $month): int
    {
        // Payment times are stored in UTC; the month is the Hungarian one.
        $end = Carbon::parse($month->format('Y-m-01'), 'Europe/Budapest')->addMonth()->utc();

        return InvoiceTaxNote::query()->whereNull('recorded_at')
            ->where(fn (Builder $query) => $query->where('treatment', InvoiceTreatment::EuReverseCharge->value)
                ->orWhere(fn (Builder $open) => $open->where('state', '<>', InvoiceTaxNote::READY)->where(fn (Builder $country) => $country->whereNull('country_code')->orWhereIn('country_code', (array) config('foreign_sales.eu_company_countries')))))
            ->whereHas('billingInvoice', fn (Builder $query) => $query->where('paid_at', '<', $end))->count();
    }

    /** @return list<int> billing invoices on the list with a refund or dispute, which may change the report */
    public function refunded(SupportCollection $notes): array
    {
        return BillingReconciliationMarker::query()->whereIn('billing_invoice_id', $notes->pluck('billing_invoice_id'))->pluck('billing_invoice_id')->unique()->values()->all();
    }

    /** @return list<list<string>> with the heading */
    public function csv(Carbon $month): array
    {
        $notes = $this->invoices($month);
        $refunded = $this->refunded($notes);
        $rows = [['buyer_vat_number', 'buyer_name', 'invoice_number', 'invoice_date', 'currency', 'amount', 'amount_huf', 'refund_or_dispute']];
        foreach ($notes as $note) {
            $rows[] = array_map($this->cell(...), [
                $note->vatValidation?->country_code.$note->vatValidation?->vat_identifier, (string) $note->billingIdentity?->legal_name, (string) $note->invoice_number,
                $note->invoice_date->toDateString(), (string) $note->billingInvoice->currency, number_format($note->billingInvoice->amount_paid / 100, 2, '.', ''),
                (string) $note->huf_amount, in_array($note->billing_invoice_id, $refunded, true) ? 'yes' : '',
            ]);
        }

        return $rows;
    }

    /** A name a buyer typed must not become a formula in the accountant's spreadsheet. */
    private function cell(string $value): string
    {
        return preg_match('/^[=+\-@\t\r]/', $value) === 1 ? "'".$value : $value;
    }

    /** @return Builder<InvoiceTaxNote> */
    private function euNotes(): Builder
    {
        return InvoiceTaxNote::query()->where('treatment', InvoiceTreatment::EuReverseCharge->value);
    }
}
