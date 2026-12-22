{{--
    Mobile shell of the Owner notifications web app: a slim header, a bottom tab bar, safe-area padding.
    No external script, font or stylesheet; the manifest link carries the session so the Owner-only manifest loads.
--}}
@props(['title', 'active' => 'alerts', 'monitoringReachable' => false])

<!DOCTYPE html>
<html lang="{{ str_replace('_', '-', app()->getLocale()) }}">
    <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
        <meta name="robots" content="noindex, nofollow">
        <meta name="csrf-token" content="{{ csrf_token() }}">
        <title>{{ __('owner.meta_title', ['page' => $title]) }}</title>
        <meta name="theme-color" content="#17212B">
        <meta name="mobile-web-app-capable" content="yes">
        <meta name="apple-mobile-web-app-capable" content="yes">
        <meta name="apple-mobile-web-app-title" content="WP CareGrid">
        <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
        <link rel="manifest" href="{{ route('owner.notifications.manifest', [], false) }}" crossorigin="use-credentials">
        <link rel="apple-touch-icon" href="{{ route('owner.notifications.icon', ['file' => 'icon-180.png'], false) }}">
        <link rel="icon" href="{{ asset('favicon.svg') }}" type="image/svg+xml">
        @vite(['resources/css/console.css', 'resources/js/app.js'])
    </head>
    <body class="min-h-screen bg-canvas pb-[calc(4rem+env(safe-area-inset-bottom))]">
        <header class="on-dark sticky top-0 z-40 bg-primary pt-[env(safe-area-inset-top)] text-on-dark">
            <div class="mx-auto flex h-14 max-w-xl items-center justify-between gap-3 px-4">
                <x-brand.logo tone="dark" :descriptor="false" class="h-7" />
                <span class="font-mono text-[11px] tracking-[0.12em] text-on-dark-muted uppercase">{{ __('owner_notifications.pwa.area') }}</span>
            </div>
        </header>

        <main id="main" tabindex="-1" class="mx-auto max-w-xl px-4 py-5 focus:outline-none">
            {{ $slot }}
        </main>

        <nav aria-label="{{ __('owner_notifications.pwa.nav') }}" class="fixed inset-x-0 bottom-0 z-40 border-t border-line bg-surface pb-[env(safe-area-inset-bottom)]">
            <ul class="mx-auto flex max-w-xl">
                @foreach (['alerts' => ['owner.notifications.alerts', 'activity'], 'preferences' => ['owner.notifications.preferences', 'cog']] as $key => [$route, $icon])
                    <li class="flex-1">
                        <a href="{{ route($route) }}" @if ($active === $key) aria-current="page" @endif
                            @class(['flex h-16 flex-col items-center justify-center gap-1 text-xs font-medium', 'text-action' => $active === $key, 'text-muted' => $active !== $key])>
                            <x-ui.icon :name="$icon" class="size-5" />
                            {{ __('owner_notifications.pwa.tabs.'.$key) }}
                        </a>
                    </li>
                @endforeach
            </ul>
        </nav>
    </body>
</html>
