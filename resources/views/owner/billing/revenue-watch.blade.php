<x-layouts.owner title="Revenue watch">
        <x-ui.section-heading title="Revenue watch" />
        <p class="mb-4 text-sm"><a class="underline" href="{{ route('owner.billing.invoice-intents.index') }}">Billing invoice intents</a> · <a class="underline" href="{{ route('owner.billing.markers.index') }}">Refund and dispute markers</a></p>
        <p class="mt-3 text-muted">Read-only estimate from paid live subscription invoices for {{ $year }}. Foreign currency is not converted; an incomplete indicator needs the accountant’s HUF figure. This page never changes prices, tax treatment, registration, sales or invoices, and sends no email.</p>
        <div class="mt-6 grid gap-4 md:grid-cols-2">
            @foreach (['aam' => 'Hungarian AAM limit', 'eu_private' => 'EU private individuals (current year)'] as $key => $label)
                @php($indicator = $indicators[$key])
                <section class="rounded-lg border border-line bg-surface p-5">
                    <h2 class="font-semibold text-primary">{{ $label }}</h2>
                    <p class="mt-2">HUF total: {{ number_format($indicator['huf']) }}</p>
                    <p>Limit: {{ $indicator['limit'] === null ? 'limit not configured' : number_format($indicator['limit']).' HUF' }}</p>
                    <p>Level: {{ $indicator['level'] }}</p>
                    @if ($indicator['incomplete'])<p class="mt-2 text-warning-ink">Incomplete: foreign currency is shown below in its original currency. Accountant’s HUF figure is needed.</p>@endif
                </section>
            @endforeach
        </div>
        <div class="mt-8 overflow-x-auto rounded-lg border border-line bg-surface">
            <table class="min-w-full text-left text-sm"><thead class="bg-subtle"><tr><th class="p-3">Country</th><th class="p-3">Buyer</th><th class="p-3">Currency</th><th class="p-3">Gross</th><th class="p-3">Refunds</th><th class="p-3">Net</th><th class="p-3">Invoices</th></tr></thead>
                <tbody>@forelse ($groups as $group)<tr class="border-t border-line"><td class="p-3">{{ $group['country'] }}</td><td class="p-3">{{ $group['buyer_type'] }}</td><td class="p-3">{{ $group['currency'] }}</td><td class="p-3">{{ number_format($group['gross']) }}</td><td class="p-3">{{ number_format($group['refunds']) }}</td><td class="p-3">{{ number_format($group['net']) }}</td><td class="p-3">{{ $group['count'] }}</td></tr>@empty<tr><td colspan="7" class="p-3 text-muted">No paid live subscription invoices found.</td></tr>@endforelse</tbody>
            </table>
        </div>
        <p class="mt-3 text-muted">Refund figures use Stripe’s cumulative amount refunded when a marker is linked to an invoice. Unlinked refunds require manual matching. No customer names or contact data are shown.</p>
        @if ($unmatchedRefunds > 0)<p class="mt-2 text-warning-ink">{{ $unmatchedRefunds }} refund marker(s) are not linked to an invoice; match them manually and subtract from the gross total.</p>@endif
</x-layouts.owner>
