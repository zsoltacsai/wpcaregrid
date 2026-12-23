<x-layouts.owner :title="__('owner.eu_sales.title')">
    <x-operator.page-header :title="__('owner.eu_sales.title')" :lead="__('owner.eu_sales.lead')" />

    <form method="GET" class="mb-4 flex flex-wrap items-end gap-2">
        <label class="text-sm">{{ __('owner.eu_sales.month') }}<input type="month" name="month" value="{{ $month->format('Y-m') }}" class="mt-1 block h-10 rounded-sm border border-line-strong bg-surface px-3 text-sm"></label>
        <x-ui.button type="submit" variant="secondary" size="sm">{{ __('owner.eu_sales.show') }}</x-ui.button>
        <a class="px-2 py-2 text-sm underline" href="{{ route('owner.billing.eu-sales.index', ['month' => $month->format('Y-m'), 'format' => 'csv']) }}">{{ __('owner.eu_sales.download') }}</a>
        <a class="px-2 py-2 text-sm underline" href="{{ route('owner.billing.invoice-data.index') }}">{{ __('owner.invoice_data.title') }}</a>
    </form>

    @if ($missing > 0)
        <p role="status" class="mb-4 rounded-md border border-warning/40 bg-warning-soft p-4 text-sm text-warning-ink">{{ trans_choice('owner.eu_sales.missing', $missing, ['count' => $missing]) }}</p>
    @endif

    @if ($notes->isEmpty())
        <p class="rounded-md border border-line bg-surface p-6 text-sm text-muted">{{ __('owner.eu_sales.empty') }}</p>
    @else
        <div class="overflow-x-auto rounded-md border border-line bg-surface">
            <table class="w-full text-left text-sm">
                <thead class="text-xs text-muted"><tr>@foreach (['vat_number', 'name', 'invoice', 'date', 'amount', 'huf', 'refund'] as $column)<th scope="col" class="px-3 py-2 font-medium">{{ __('owner.eu_sales.columns.'.$column) }}</th>@endforeach</tr></thead>
                <tbody class="divide-y divide-line">
                    @foreach ($notes as $note)
                        <tr>
                            <td class="px-3 py-2 font-mono">{{ $note->vatValidation?->country_code }}{{ $note->vatValidation?->vat_identifier }}</td>
                            <td class="px-3 py-2">{{ $note->billingIdentity?->legal_name }}</td>
                            <td class="px-3 py-2">{{ $note->invoice_number }}</td>
                            <td class="px-3 py-2">{{ $note->invoice_date->toDateString() }}</td>
                            <td class="px-3 py-2 tabular-nums">{{ $note->billingInvoice->money()?->format() }}</td>
                            <td class="px-3 py-2 tabular-nums">{{ number_format($note->huf_amount, 0, '.', ' ') }}</td>
                            <td class="px-3 py-2">{{ in_array($note->billing_invoice_id, $refunded, true) ? __('owner.eu_sales.refund') : '' }}</td>
                        </tr>
                    @endforeach
                </tbody>
                <tfoot><tr class="border-t border-line font-semibold"><td class="px-3 py-2" colspan="5">{{ __('owner.eu_sales.total') }}</td><td class="px-3 py-2 tabular-nums">{{ number_format($notes->sum('huf_amount'), 0, '.', ' ') }}</td><td></td></tr></tfoot>
            </table>
        </div>
    @endif
</x-layouts.owner>
