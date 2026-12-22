{{-- One figure in the dashboard's metric strip. `metric` matches App\Content\DemoDashboard::metrics(). --}}
@props(['metric'])

@php
    $tones = ['positive' => 'text-accent-ink', 'neutral' => 'text-muted', 'warning' => 'text-warning-ink', 'danger' => 'text-danger-ink'];
@endphp

<div {{ $attributes->class('px-4 py-4 sm:px-5') }}>
    <p class="flex items-center gap-2 text-[13px] text-muted"><x-ui.icon :name="$metric['icon']" class="size-4 {{ $tones[$metric['tone']] }}" />{{ __("dashboard.metrics.{$metric['key']}.label") }}</p>
    <p class="mt-1 text-2xl font-semibold text-primary tabular-nums">{{ $metric['value'] }}</p>
    <p class="truncate text-xs text-muted">{{ __("dashboard.metrics.{$metric['key']}.detail") }}</p>
</div>
