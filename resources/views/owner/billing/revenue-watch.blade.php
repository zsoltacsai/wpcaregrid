@php
    $forints = fn (int $amount): string => number_format($amount, 0, '.', ' ').' HUF';
    $money = fn (int $amount, string $currency): string => number_format($amount / 100, $currency === 'HUF' ? 0 : 2, '.', ' ').' '.$currency;
@endphp
<x-layouts.owner :title="__('owner.revenue_watch.title')">
    <x-operator.page-header :title="__('owner.revenue_watch.title')" :lead="__('owner.revenue_watch.lead')" />

    <nav class="mb-4 flex flex-wrap gap-4 text-sm" aria-label="{{ __('owner.revenue_watch.year') }}">
        @foreach ([$current, $current - 1] as $option)
            <a class="{{ $year === $option ? 'font-semibold text-primary' : 'underline' }}" @if ($year === $option) aria-current="page" @endif href="{{ route('owner.billing.revenue-watch', ['year' => $option]) }}">{{ $option }}</a>
        @endforeach
    </nav>

    <div class="grid gap-3 md:grid-cols-2">
        @foreach ($indicators as $name => $indicator)
            <section class="rounded-md border border-line bg-surface p-4" data-indicator="{{ $name }}">
                <div class="flex flex-wrap items-start justify-between gap-2">
                    <h2 class="text-sm font-semibold text-primary">{{ __('owner.revenue_watch.indicators.'.$name) }}</h2>
                    @if ($indicator['attention'])<x-ui.status-badge tone="warning">{{ __('owner.revenue_watch.tell_accountant') }}</x-ui.status-badge>@endif
                </div>
                <p class="mt-2 text-2xl font-semibold text-primary tabular-nums">{{ $forints($indicator['huf']) }}</p>
                <p class="mt-1 text-sm text-muted">{{ $indicator['limit'] === null ? __('owner.revenue_watch.no_limit') : __('owner.revenue_watch.of_limit', ['percent' => $indicator['percent'], 'limit' => $forints($indicator['limit'])]) }}</p>
                @if ($indicator['unknown'] > 0)<p class="mt-2 text-sm text-warning-ink">{{ trans_choice('owner.revenue_watch.unknown', $indicator['unknown'], ['count' => $indicator['unknown']]) }}</p>@endif
                <p class="mt-2 text-xs text-muted">{{ __('owner.revenue_watch.notes.'.$name) }}</p>
            </section>
        @endforeach
    </div>

    @if ($withoutNote > 0)
        <p role="status" class="mt-4 rounded-md border border-warning/40 bg-warning-soft p-4 text-sm text-warning-ink">{{ trans_choice('owner.revenue_watch.without_note', $withoutNote, ['count' => $withoutNote]) }}</p>
    @endif
    @if ($unlinkedRefunds > 0)
        <p role="status" class="mt-4 rounded-md border border-warning/40 bg-warning-soft p-4 text-sm text-warning-ink">{{ trans_choice('owner.revenue_watch.unlinked_refunds', $unlinkedRefunds, ['count' => $unlinkedRefunds]) }} <a class="underline" href="{{ route('owner.billing.markers.index', ['status' => 'all']) }}">{{ __('owner.billing_markers.title') }}</a></p>
    @endif

    @if ($groups === [])
        <p class="mt-4 rounded-md border border-line bg-surface p-6 text-sm text-muted">{{ __('owner.revenue_watch.empty') }}</p>
    @else
        <div class="mt-4 overflow-x-auto rounded-md border border-line bg-surface">
            <table class="w-full text-left text-sm">
                <thead class="text-xs text-muted"><tr>@foreach (['country', 'buyer', 'count', 'paid', 'refunded', 'huf', 'counts'] as $column)<th scope="col" class="px-3 py-2 font-medium">{{ __('owner.revenue_watch.columns.'.$column) }}</th>@endforeach</tr></thead>
                <tbody class="divide-y divide-line">
                    @foreach ($groups as $group)
                        <tr>
                            <td class="px-3 py-2">{{ $group['country'] }}</td>
                            <td class="px-3 py-2">{{ __('owner.revenue_watch.buyers.'.$group['buyer']) }}</td>
                            <td class="px-3 py-2 tabular-nums">{{ $group['count'] }}</td>
                            <td class="px-3 py-2 tabular-nums">{{ $money($group['paid'], $group['currency']) }}</td>
                            <td class="px-3 py-2 tabular-nums">{{ $money($group['refunded'], $group['currency']) }}</td>
                            <td class="px-3 py-2 tabular-nums">{{ $forints($group['huf']) }}@if ($group['huf_unknown'] > 0) (+ {{ $group['huf_unknown'] }} ?)@endif</td>
                            <td class="px-3 py-2">{{ implode(', ', array_filter([$group['exemption'] ? __('owner.revenue_watch.counts.exemption') : null, $group['eu_private'] ? __('owner.revenue_watch.counts.eu_private') : null])) ?: '—' }}</td>
                        </tr>
                    @endforeach
                </tbody>
            </table>
        </div>
        @if (array_sum(array_column($groups, 'refunded')) > 0)<p class="mt-2 text-xs text-muted">{{ __('owner.revenue_watch.refund_note') }}</p>@endif
    @endif
</x-layouts.owner>
