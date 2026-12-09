@if ($connector?->isOutdated() && ($connector->update_status['enabled'] ?? null) === false)
    <p class="mt-2 text-sm text-muted">{{ __('connector.automatic_updates_off') }}</p>
@endif
@if ($connector?->update_status && isset($connector->update_status['result']))
    <p class="mt-2 text-sm text-muted">{{ __('connector.update_result', ['result' => __('connector.update_results.'.$connector->update_status['result'])]) }}</p>
@endif
