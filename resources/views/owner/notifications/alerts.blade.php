<x-layouts.owner-app :title="__('owner_notifications.pwa.tabs.alerts')" active="alerts" :monitoring-reachable="$monitoringReachable">
    <div class="flex items-center justify-between gap-3">
        <h1 class="text-xl font-semibold text-primary">{{ __('owner_notifications.pwa.alerts.title') }}</h1>
        <a href="{{ route('owner.notifications.alerts') }}" class="inline-flex h-9 items-center rounded-sm border border-line-strong bg-surface px-3 text-sm font-medium text-primary">{{ __('owner_notifications.pwa.alerts.refresh') }}</a>
    </div>

    <div class="mt-4 space-y-3" data-testid="alerts-list">
        @forelse ($incidents as $incident)
            <article class="rounded-sm border border-line bg-surface p-4" data-incident="{{ $incident->id }}" data-severity="{{ $incident->severity->value }}">
                <div class="flex flex-wrap items-center gap-2">
                    <x-ui.status-badge :tone="$incident->severity->value === 'critical' ? 'danger' : ($incident->severity->value === 'warning' ? 'warning' : 'neutral')">{{ __('owner_notifications.pwa.severity.'.$incident->severity->value) }}</x-ui.status-badge>
                    <span class="font-mono text-xs text-muted">{{ __('owner_notifications.pwa.alerts.scope.'.$incident->scope->value) }}</span>
                </div>
                <h2 class="mt-2 text-sm font-semibold text-primary">{{ \App\Monitoring\MonitoringReason::label($incident->reason_code) }}</h2>
                <p class="mt-1 text-xs text-muted">{{ __('owner_notifications.pwa.alerts.since') }} <time datetime="{{ $incident->opened_at?->toIso8601String() }}">@displayDateTime($incident->opened_at, 'Y-m-d H:i T')</time> · {{ __('owner_notifications.pwa.alerts.last_seen') }} <time datetime="{{ $incident->last_observed_at?->toIso8601String() }}">@displayDateTime($incident->last_observed_at, 'H:i T')</time></p>
            </article>
        @empty
            <p class="rounded-sm border border-line bg-surface p-4 text-sm text-muted" data-testid="alerts-empty">{{ __('owner_notifications.pwa.alerts.none') }}</p>
        @endforelse
    </div>

    @if ($monitoringReachable)
        <p class="mt-5"><a href="{{ route('owner.monitoring.index') }}" class="text-sm font-medium text-action underline">{{ __('owner_notifications.pwa.alerts.open_monitoring') }}</a></p>
    @endif
</x-layouts.owner-app>
