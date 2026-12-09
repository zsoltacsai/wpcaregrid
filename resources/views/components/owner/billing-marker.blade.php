{{--
    One refund or dispute marker, as Stripe reported it. Recorded for a human to review; WP CareGrid
    has changed no subscription, invoice or access because of it. Never rendered in the customer area.
--}}
@props(['marker', 'showCustomer' => true])

@php
    $isDispute = $marker->isDispute();
    $money = $marker->money();
    $statusTone = ['open' => 'warning', 'acknowledged' => 'neutral', 'resolved' => 'positive'][$marker->status] ?? 'neutral';
    $disputeTone = match (true) {
        $marker->external_status === 'lost' => 'danger',
        $marker->external_status === 'won' => 'positive',
        in_array($marker->external_status, ['unknown', null], true) => 'neutral',
        default => 'warning',
    };
@endphp

<article class="rounded-md border border-line bg-surface p-4" data-marker="{{ $marker->uuid }}" data-kind="{{ $marker->kind }}" data-status="{{ $marker->status }}">
    <div class="flex flex-wrap items-start justify-between gap-3">
        <div class="min-w-0">
            <h3 class="text-sm font-semibold text-primary">
                {{ __('owner.billing_markers.kinds.'.$marker->kind) }}
                · {{ $money?->format() ?? __('owner.billing_markers.amount_unknown') }}
            </h3>
            <p class="mt-0.5 text-xs text-muted">@displayDateTime($marker->created_at)</p>
        </div>
        <div class="flex flex-wrap items-center gap-2">
            @if ($isDispute)
                <x-ui.status-badge :tone="$disputeTone">{{ __('owner.billing_markers.dispute_statuses.'.($marker->external_status ?? 'unknown')) }}</x-ui.status-badge>
            @else
                <x-ui.status-badge tone="neutral">{{ __('owner.billing_markers.refund_scopes.'.$marker->refundScope()) }}</x-ui.status-badge>
            @endif
            <x-ui.status-badge :tone="$statusTone">{{ __('owner.billing_markers.statuses.'.$marker->status) }}</x-ui.status-badge>
        </div>
    </div>

    <dl class="mt-3 grid grid-cols-[minmax(0,130px)_minmax(0,1fr)] gap-x-3 gap-y-1 text-xs">
        @if ($showCustomer)
            <dt class="text-muted">{{ __('owner.billing_markers.customer') }}</dt>
            <dd>
                @if ($marker->customer)
                    <a href="{{ route('owner.customers.show', $marker->customer) }}" class="text-primary hover:underline">{{ $marker->customer->fullName() }} · {{ $marker->customer->email }}</a>
                @else
                    <span class="text-muted">{{ __('owner.billing_markers.not_linked') }}</span>
                @endif
            </dd>
        @endif
        @if ($marker->isRefund() && $marker->charge_amount !== null)
            <dt class="text-muted">{{ __('owner.billing_markers.charge_amount') }}</dt><dd class="tabular-nums">{{ $marker->money('charge_amount')?->format() ?? '—' }}</dd>
        @endif
        @if ($isDispute && $marker->reason)
            <dt class="text-muted">{{ __('owner.billing_markers.reason') }}</dt><dd class="font-mono">{{ $marker->reason }}</dd>
        @endif
        <dt class="text-muted">{{ $isDispute ? __('owner.billing_markers.dispute_id') : __('owner.billing_markers.charge_id') }}</dt><dd class="font-mono break-all">{{ $marker->stripe_object_id }}</dd>
        @if ($isDispute && $marker->stripe_charge_id)
            <dt class="text-muted">{{ __('owner.billing_markers.charge_id') }}</dt><dd class="font-mono break-all">{{ $marker->stripe_charge_id }}</dd>
        @endif
        <dt class="text-muted">{{ __('owner.billing_markers.payment_intent') }}</dt><dd class="font-mono break-all">{{ $marker->stripe_payment_intent_id ?: '—' }}</dd>
        @if ($marker->billingInvoice)
            <dt class="text-muted">{{ __('owner.billing_markers.invoice') }}</dt><dd class="font-mono break-all">{{ $marker->billingInvoice->stripe_invoice_id }}</dd>
        @endif
        <dt class="text-muted">{{ __('owner.billing_markers.last_event') }}</dt><dd>@displayDateTime($marker->last_stripe_event_at)</dd>
    </dl>

    <p class="mt-3 text-xs text-muted">{{ __('owner.billing_markers.review_only') }}</p>

    {{-- The production_owner profile keeps these routes closed (the gate opens no billing mutation), so no button that ends in a 404. --}}
    @if ($marker->status !== 'resolved' && config('marketing_release.profile') !== 'production_owner' && auth('owner')->user()?->can('owner.billing.invoices.view'))
        <div class="mt-3 flex flex-wrap gap-2 border-t border-line pt-3">
            @if ($marker->status === 'open')
                <form method="POST" action="{{ route('owner.billing.markers.acknowledge', $marker) }}">
                    @csrf
                    <x-ui.button type="submit" variant="secondary" size="sm">{{ __('owner.billing_markers.acknowledge') }}</x-ui.button>
                </form>
            @endif
            <form method="POST" action="{{ route('owner.billing.markers.resolve', $marker) }}">
                @csrf
                <x-ui.button type="submit" variant="secondary" size="sm">{{ __('owner.billing_markers.resolve') }}</x-ui.button>
            </form>
        </div>
    @endif
</article>
