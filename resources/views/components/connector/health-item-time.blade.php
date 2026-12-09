@props(['finding'])
@php
    $measuredAt = isset($finding['checked_at']) ? \Illuminate\Support\Carbon::parse($finding['checked_at']) : null;
    $stale = $measuredAt?->lessThanOrEqualTo(now()->subSeconds(max(1, (int) config('connector.health_freshness_seconds', 3600)))) ?? false;
@endphp
<span class="block text-xs text-muted">{{ $measuredAt ? __('connector.account.health_item_as_of', ['time' => app(\App\Support\DisplayDateTime::class)->format($measuredAt)]) : __('connector.account.health_item_time_unknown') }}</span>
@if ($stale)
    <span class="block text-xs text-warning-ink">{{ __('connector.account.health_item_stale') }}</span>
@endif
