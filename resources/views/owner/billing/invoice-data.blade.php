<x-layouts.owner :title="__('owner.invoice_data.title')">
    <x-operator.page-header :title="__('owner.invoice_data.title')" :lead="__('owner.invoice_data.lead')" />

    <nav class="mb-4 flex flex-wrap gap-4 text-sm" aria-label="{{ __('owner.invoice_data.filter') }}">
        @foreach (\App\Http\Controllers\Owner\InvoiceDataController::FILTERS as $option)
            <a class="{{ $filter === $option ? 'font-semibold text-primary' : 'underline' }}" @if ($filter === $option) aria-current="page" @endif href="{{ route('owner.billing.invoice-data.index', ['filter' => $option]) }}">{{ __('owner.invoice_data.filters.'.$option) }}</a>
        @endforeach
        <a class="underline" href="{{ route('owner.billing.eu-sales.index') }}">{{ __('owner.eu_sales.title') }}</a>
    </nav>

    @if ($errors->any())
        <p role="alert" class="mb-4 rounded-md border border-danger/40 bg-surface p-4 text-sm text-danger-ink">{{ $errors->first() }}</p>
    @endif

    @if (! $canChange)
        <p role="status" class="mb-4 rounded-md border border-warning/40 bg-warning-soft p-4 text-sm text-warning-ink">{{ __('owner.invoice_data.closed') }}</p>
    @endif

    @forelse ($notes as $note)
        @php
            $invoice = $note->billingInvoice;
            $identity = $note->billingIdentity;
            $check = $note->vatValidation;
            $tone = ['checking' => 'neutral', 'decision' => 'warning', 'ready' => 'positive'][$note->state];
        @endphp
        <article class="mb-3 min-w-0 rounded-md border border-line bg-surface p-4" data-note="{{ $note->uuid }}">
            <div class="flex flex-wrap items-start justify-between gap-3">
                <h2 class="font-semibold break-words text-primary">{{ $invoice->money()?->format() ?? '—' }} · {{ $identity?->legal_name ?? __('owner.invoice_data.no_details') }}</h2>
                <x-ui.status-badge :tone="$note->recorded() ? 'neutral' : $tone">{{ __('owner.invoice_data.states.'.($note->recorded() ? 'recorded' : $note->state)) }}</x-ui.status-badge>
            </div>

            <dl class="mt-3 grid grid-cols-[minmax(0,150px)_minmax(0,1fr)] gap-x-3 gap-y-1 text-sm">
                @if ($note->treatment && $note->state === 'ready')
                    <dt class="text-muted">{{ __('owner.invoice_data.text') }}</dt>
                    <dd class="font-semibold text-primary">{{ $note->treatment->invoiceText() ?? __('owner.invoice_data.text_from_accountant') }}</dd>
                    @if ($note->treatment->szamlazzCode())
                        <dt class="text-muted">{{ __('owner.invoice_data.code') }}</dt><dd class="font-mono">{{ $note->treatment->szamlazzCode() }}</dd>
                    @endif
                @endif
                <dt class="text-muted">{{ __('owner.invoice_data.paid') }}</dt><dd>@displayDateTime($invoice->paid_at)</dd>
                <dt class="text-muted">{{ __('owner.invoice_data.stripe_invoice') }}</dt><dd class="font-mono break-all">{{ $invoice->stripe_invoice_id }}</dd>
                @if ($customer = $note->customer())
                    <dt class="text-muted">{{ __('owner.invoice_data.customer') }}</dt><dd><a class="text-primary underline" href="{{ route('owner.customers.show', $customer) }}">{{ $customer->fullName() }}</a></dd>
                @endif
                @if ($identity)
                    <dt class="text-muted">{{ __('owner.invoice_data.address') }}</dt>
                    <dd class="break-words">{{ implode(', ', array_filter([$identity->country_code, trim($identity->postal_code.' '.$identity->city), $identity->region, $identity->address_line1, $identity->address_line2])) }}</dd>
                    <dt class="text-muted">{{ __('owner.invoice_data.tax_number') }}</dt><dd class="break-all">{{ $identity->tax_identifier ?: '—' }}</dd>
                @endif
                @if ($check)
                    <dt class="text-muted">{{ __('owner.invoice_data.vies') }}</dt>
                    <dd class="break-words">{{ __('owner.invoice_data.vies_status.'.$check->status->value) }} · @displayDateTime($check->checked_at)<br>
                        {{ __('owner.invoice_data.vies_name') }}: {{ $check->provider_name ?: __('owner.invoice_data.vies_nothing') }}<br>
                        {{ __('owner.invoice_data.vies_address') }}: {{ $check->provider_address ?: __('owner.invoice_data.vies_nothing') }}</dd>
                @endif
                @if (in_array($note->billing_invoice_id, $refunded, true))
                    <dt class="text-muted">{{ __('owner.eu_sales.columns.refund') }}</dt><dd><a class="underline" href="{{ route('owner.billing.markers.index', ['status' => 'all']) }}">{{ __('owner.invoice_data.refunded') }}</a></dd>
                @endif
                @if ($note->recorded())
                    <dt class="text-muted">{{ __('owner.invoice_data.issued') }}</dt><dd>{{ $note->invoice_number }} · {{ $note->invoice_date->toDateString() }} · {{ number_format($note->huf_amount, 0, '.', ' ') }} HUF</dd>
                @endif
            </dl>

            @if ($note->reasons)
                <div class="mt-3 text-sm">
                    <p class="font-medium text-primary">{{ __($note->state === 'decision' ? 'owner.invoice_data.reasons_open' : ($note->decided_at ? 'owner.invoice_data.reasons_decided' : 'owner.invoice_data.reasons_same')) }}</p>
                    <ul class="mt-1 list-disc pl-5">
                        @foreach ($note->reasons as $reason)<li>{{ __('owner.invoice_data.reasons.'.$reason) }}</li>@endforeach
                    </ul>
                </div>
            @endif

            @if ($canChange)
                <div class="mt-3 flex flex-wrap items-end gap-3 border-t border-line pt-3">
                    @if ($note->state !== 'checking')
                        @if ($note->state === 'ready')<details class="w-full"><summary class="cursor-pointer text-sm underline">{{ __('owner.invoice_data.change') }}</summary>@endif
                        <form method="POST" action="{{ route('owner.billing.invoice-data.decide', $note) }}" class="flex flex-wrap items-end gap-2">
                            @csrf
                            <input type="hidden" name="seen" value="{{ $note->seen() }}">
                            <label class="text-sm">{{ __('owner.invoice_data.decide_label') }}
                                <select name="treatment" required class="mt-1 block h-10 rounded-sm border border-line-strong bg-surface px-3 text-sm">
                                    <option value="">{{ __('owner.invoice_data.choose') }}</option>
                                    @foreach ($choices($note) as $choice)<option value="{{ $choice->value }}">{{ __('owner.invoice_data.treatments.'.$choice->value) }}</option>@endforeach
                                </select>
                            </label>
                            <x-ui.button type="submit" size="sm">{{ __('owner.invoice_data.decide') }}</x-ui.button>
                        </form>
                        @if ($note->state === 'ready')</details>@endif
                    @endif
                    @if ($note->state === 'ready')
                        <form method="POST" action="{{ route('owner.billing.invoice-data.record', $note) }}" class="flex flex-wrap items-end gap-2">
                            @csrf
                            <label class="text-sm">{{ __('owner.invoice_data.invoice_number') }}<input name="invoice_number" value="{{ $note->invoice_number }}" maxlength="64" required class="mt-1 block h-10 rounded-sm border border-line-strong bg-surface px-3 text-sm"></label>
                            <label class="text-sm">{{ __('owner.invoice_data.invoice_date') }}<input type="date" name="invoice_date" value="{{ $note->invoice_date?->toDateString() }}" required class="mt-1 block h-10 rounded-sm border border-line-strong bg-surface px-3 text-sm"></label>
                            @if ($invoice->currency !== 'HUF')
                                <label class="text-sm">{{ __('owner.invoice_data.huf_amount') }}<input name="huf_amount" inputmode="numeric" pattern="[0-9]+" value="{{ $note->huf_amount }}" required class="mt-1 block h-10 rounded-sm border border-line-strong bg-surface px-3 text-sm"></label>
                            @endif
                            <x-ui.button type="submit" size="sm">{{ __($note->recorded() ? 'owner.invoice_data.correct' : 'owner.invoice_data.record') }}</x-ui.button>
                        </form>
                    @endif
                    @if (! $note->recorded() && $note->state !== 'checking')
                        <form method="POST" action="{{ route('owner.billing.invoice-data.recheck', $note) }}">@csrf<x-ui.button type="submit" variant="secondary" size="sm">{{ __('owner.invoice_data.recheck') }}</x-ui.button></form>
                    @endif
                </div>
            @endif
        </article>
    @empty
        <p class="rounded-md border border-line bg-surface p-6 text-sm text-muted">{{ __('owner.invoice_data.empty') }}</p>
    @endforelse
    <div class="mt-4">{{ $notes->links() }}</div>
</x-layouts.owner>
