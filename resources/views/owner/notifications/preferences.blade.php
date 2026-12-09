<x-layouts.owner-app :title="__('owner_notifications.pwa.tabs.preferences')" active="preferences" :monitoring-reachable="$monitoringReachable">
    <div
        x-data="ownerNotifications({
            publicKey: @js($vapidPublicKey),
            messages: @js([
                'load_failed' => __('owner_notifications.pwa.prefs.load_failed'),
                'saved' => __('owner_notifications.pwa.prefs.saved'),
                'enabled' => __('owner_notifications.pwa.push.enabled'),
                'not_configured' => __('owner_notifications.pwa.push.not_configured'),
                'test_sent' => __('owner_notifications.pwa.push.test_sent'),
                'test_failed' => __('owner_notifications.pwa.push.test_failed'),
                'device_unnamed' => __('owner_notifications.pwa.push.device_unnamed'),
                'last_success' => __('owner_notifications.pwa.push.last_success'),
                'severity' => [
                    'critical' => __('owner_notifications.pwa.severity.critical'),
                    'warning' => __('owner_notifications.pwa.severity.warning'),
                    'info' => __('owner_notifications.pwa.severity.info'),
                ],
            ]),
        })"
        x-init="init()"
        data-testid="notification-settings"
    >
        <h1 class="text-xl font-semibold text-primary">{{ __('owner_notifications.pwa.prefs.title') }}</h1>
        <p class="mt-1 text-sm text-muted">{{ __('owner_notifications.pwa.prefs.lead') }}</p>

        <p x-show="error" x-cloak role="alert" class="mt-4 rounded-sm border border-danger/30 bg-danger-soft p-3 text-sm text-danger-ink" x-text="error"></p>
        <p x-show="notice" x-cloak role="status" class="mt-4 rounded-sm border border-accent/35 bg-accent-soft p-3 text-sm text-accent-ink" x-text="notice"></p>

        <section class="mt-5 rounded-sm border border-line bg-surface" aria-labelledby="prefs-heading">
            <h2 id="prefs-heading" class="border-b border-line px-4 py-3 text-sm font-semibold text-primary">{{ __('owner_notifications.pwa.prefs.channels') }}</h2>
            <div class="divide-y divide-line">
                @foreach (['critical', 'warning', 'info'] as $severity)
                    <div class="px-4 py-3" data-severity-row="{{ $severity }}">
                        <p class="text-sm font-medium text-primary">{{ __('owner_notifications.pwa.severity.'.$severity) }}</p>
                        <div class="mt-2 flex flex-wrap gap-x-6 gap-y-2">
                            @foreach (['email' => __('owner_notifications.pwa.prefs.email'), 'push' => __('owner_notifications.pwa.prefs.push')] as $channel => $label)
                                <label class="flex min-h-11 items-center gap-3 text-sm">
                                    <input type="checkbox" class="size-5 rounded-sm border-line-strong"
                                        data-testid="toggle-{{ $severity }}-{{ $channel }}"
                                        :checked="preferences.{{ $severity }}.{{ $channel }}"
                                        :disabled="busy || loading || locked('{{ $severity }}', '{{ $channel }}')"
                                        @change="toggle('{{ $severity }}', '{{ $channel }}')">
                                    {{ $label }}
                                </label>
                            @endforeach
                        </div>
                        @if ($severity === 'critical')
                            <p class="mt-1 text-xs text-muted">{{ __('owner_notifications.pwa.prefs.critical_note') }}</p>
                        @endif
                    </div>
                @endforeach
            </div>
        </section>

        <p x-show="unreachable.length" x-cloak role="alert" data-testid="unreachable-warning" class="mt-3 rounded-sm border border-warning/40 bg-warning-soft p-3 text-sm text-warning-ink">
            {{ __('owner_notifications.pwa.prefs.unreachable') }}
            <span class="font-medium" x-text="unreachableLabels()"></span>
        </p>
        <p x-show="unreachable.includes('critical')" x-cloak class="mt-2 text-xs text-muted">{{ __('owner_notifications.pwa.prefs.critical_fallback') }}</p>

        <section class="mt-5 rounded-sm border border-line bg-surface p-4" aria-labelledby="push-heading">
            <h2 id="push-heading" class="text-sm font-semibold text-primary">{{ __('owner_notifications.pwa.push.title') }}</h2>

            <p x-show="!loading && !pushConfigured" x-cloak data-testid="push-not-configured" class="mt-2 text-sm text-muted">{{ __('owner_notifications.pwa.push.not_configured') }}</p>

            <div x-show="pushConfigured" x-cloak>
                <p x-show="support === 'ios_not_installed'" x-cloak data-testid="ios-guide" class="mt-2 rounded-sm border border-warning/40 bg-warning-soft p-3 text-sm text-warning-ink">
                    {{ __('owner_notifications.pwa.push.ios_intro') }}
                </p>
                <p x-show="support === 'unsupported'" x-cloak class="mt-2 text-sm text-muted">{{ __('owner_notifications.pwa.push.unsupported') }}</p>
                <p x-show="support === 'denied'" x-cloak class="mt-2 text-sm text-muted">{{ __('owner_notifications.pwa.push.denied') }}</p>

                <div class="mt-3 flex flex-wrap gap-2">
                    <button type="button" class="inline-flex h-11 items-center justify-center rounded-sm bg-action px-4 text-sm font-medium text-white hover:bg-action-hover disabled:opacity-50"
                        data-testid="enable-push" :disabled="busy || support !== 'ready'" @click="enablePush()">{{ __('owner_notifications.pwa.push.enable') }}</button>
                    <button type="button" class="inline-flex h-11 items-center justify-center rounded-sm border border-line-strong bg-surface px-4 text-sm font-medium text-primary disabled:opacity-50"
                        data-testid="send-test" :disabled="busy || devices.length === 0" @click="sendTest()">{{ __('owner_notifications.pwa.push.test') }}</button>
                </div>

                <h3 class="mt-4 text-xs font-semibold tracking-wide text-muted uppercase">{{ __('owner_notifications.pwa.push.devices') }}</h3>
                <p x-show="devices.length === 0" class="mt-1 text-sm text-muted">{{ __('owner_notifications.pwa.push.no_devices') }}</p>
                <ul class="mt-1 divide-y divide-line" data-testid="device-list">
                    <template x-for="device in devices" :key="device.id">
                        <li class="flex items-center justify-between gap-3 py-2 text-sm">
                            <span><span x-text="device.device_name || messages.device_unnamed"></span>
                                <span class="block text-xs text-muted" x-show="device.last_success_at" x-text="messages.last_success + ' ' + device.last_success_at.slice(0, 16).replace('T', ' ') + ' UTC'"></span></span>
                            <button type="button" class="h-9 rounded-sm border border-line-strong px-3 text-xs font-medium text-primary" :disabled="busy" @click="removeDevice(device.id)">{{ __('owner_notifications.pwa.push.remove') }}</button>
                        </li>
                    </template>
                </ul>
            </div>
        </section>

        <section class="mt-5 rounded-sm border border-line bg-surface p-4" aria-labelledby="ios-heading">
            <h2 id="ios-heading" class="text-sm font-semibold text-primary">{{ __('owner_notifications.pwa.ios.title') }}</h2>
            <ol class="mt-2 list-decimal space-y-1 pl-5 text-sm text-ink">
                @foreach (__('owner_notifications.pwa.ios.steps') as $step)<li>{{ $step }}</li>@endforeach
            </ol>
            <p class="mt-2 text-xs text-muted">{{ __('owner_notifications.pwa.ios.note') }}</p>
        </section>
    </div>
</x-layouts.owner-app>
