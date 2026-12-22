{{-- home: the homepage's navy bar with the day/night switch; the logo scrolls to the top of the page. --}}
@props(['localeForm' => null, 'home' => false])

@php
    $marketingRoutes = app(\App\Localization\MarketingRoutes::class);
    $site = \App\Content\HomepageContent::current();
    $navigation = $site->navigation();
    $labels = $site->section('site.navigation');
    $links = config('marketing.links');
    $marketingOnly = config('marketing_release.profile', 'marketing_only') === 'marketing_only';
    $quietButton = $home ? 'inverse-outline' : 'ghost';
@endphp

<header
    x-data="{ open: false, scrolled: false, leave() { this.open = false; this.$refs.menu.style.display = 'none' } }"
    x-init="requestAnimationFrame(() => scrolled = window.scrollY > 8)"
    @scroll.window.passive="scrolled = window.scrollY > 8"
    @keydown.escape.window="if (open) { open = false; $refs.menuButton.focus() }"
    @resize.window.debounce.150ms="if (window.innerWidth >= 1024) open = false"
    x-bind:data-raised="scrolled || open"
    @class([
        'sticky top-0 z-50',
        'hp-header on-dark text-on-dark' => $home,
        'border-b border-transparent bg-canvas transition-shadow duration-200 data-raised:border-line data-raised:shadow-header' => ! $home,
    ])
>
    <x-ui.container class="flex h-16 items-center justify-between gap-6 lg:h-[72px]">
        <a href="{{ $home ? '#top' : $marketingRoutes->home() }}" class="shrink-0 rounded-sm" aria-label="{{ __('home.home_link') }}">
            <x-brand.logo :tone="$home ? 'dark' : 'light'" :descriptor="false" class="h-8 lg:h-9" />
        </a>

        <nav aria-label="{{ __('home.nav.label') }}" class="hidden lg:block">
            <ul class="flex items-center gap-6 xl:gap-8">
                @foreach ($navigation as $item)
                    <li>
                        <a href="{{ $item['href'] }}" @class(['rounded-sm text-sm font-medium transition-colors', 'text-on-navy-muted hover:text-on-dark' => $home, 'text-ink hover:text-accent-ink' => ! $home])>
                            {{ $item['label'] }}
                        </a>
                    </li>
                @endforeach
            </ul>
        </nav>

        <div class="hidden items-center gap-2 lg:flex">
            <x-site.language-switcher :form="$localeForm" :compact="$home" :tone="$home ? 'dark' : 'light'" />
            @if ($home)
                <x-site.theme-toggle />
            @endif
            @unless ($marketingOnly)
                @auth
                    <x-ui.button :href="route('account.dashboard')" :variant="$quietButton">{{ __('account.nav.label') }}</x-ui.button>
                @else
                    <x-ui.button :href="$links['login']" :variant="$quietButton">{{ $labels['login_label'] }}</x-ui.button>
                @endauth
            @endunless
            <x-ui.button :href="$marketingRoutes->home().'#pricing'">{{ $labels['cta_label'] }}</x-ui.button>
        </div>

        @if ($home)
            <x-site.theme-toggle class="ml-auto lg:hidden" />
        @endif
        <button
            type="button"
            x-ref="menuButton"
            data-needs-js
            @click="open = !open"
            @class(['-mr-2 inline-flex size-11 items-center justify-center rounded-sm lg:hidden', 'text-on-dark hover:bg-white/10' => $home, 'text-primary hover:bg-subtle' => ! $home])
            aria-controls="mobile-menu"
            aria-expanded="false"
            :aria-expanded="open.toString()"
        >
            <span class="sr-only" x-text="open ? @js(__('home.nav.close_menu')) : @js(__('home.nav.open_menu'))">{{ __('home.nav.open_menu') }}</span>
            <x-ui.icon name="menu" class="size-6" x-show="!open" />
            <x-ui.icon name="close" class="size-6" x-show="open" x-cloak />
        </button>
    </x-ui.container>

    {{-- leave(): the open menu is part of the header's height and x-show hides it a frame late, so a link hides it at once;
         otherwise the browser measures the target with the menu open and scrolls too far. --}}
    <div
        id="mobile-menu"
        x-ref="menu"
        x-show="open"
        x-cloak
        @class(['max-h-[calc(100dvh-64px)] overflow-y-auto border-t lg:hidden', 'border-dark-line bg-navy' => $home, 'border-line bg-canvas' => ! $home])
    >
        <x-ui.container class="py-4">
            <nav aria-label="{{ __('home.nav.mobile_label') }}">
                <ul @class(['divide-y', 'divide-dark-line' => $home, 'divide-line' => ! $home])>
                    @foreach ($navigation as $item)
                        <li>
                            <a
                                href="{{ $item['href'] }}"
                                @click="leave()"
                                @class(['flex h-12 items-center justify-between text-base font-medium', 'text-on-dark' => $home, 'text-primary' => ! $home])
                            >
                                {{ $item['label'] }}
                                <x-ui.icon name="arrow-right" @class(['size-4', 'text-on-navy-muted' => $home, 'text-muted' => ! $home]) />
                            </a>
                        </li>
                    @endforeach
                </ul>
            </nav>

            <div @class(['mt-4 border-t pt-4', 'flex items-center gap-3 border-dark-line' => $home, 'border-line' => ! $home])>
                <x-site.language-switcher :form="$localeForm" :compact="$home" :tone="$home ? 'dark' : 'light'" @class(['-ml-3' => ! $home]) />
            </div>

            <div class="mt-4 grid grid-cols-2 gap-2 pb-2">
                @unless ($marketingOnly)
                    @auth
                        <x-ui.button :href="route('account.dashboard')" :variant="$home ? 'inverse-outline' : 'secondary'" size="lg">{{ __('account.nav.label') }}</x-ui.button>
                    @else
                        <x-ui.button :href="$links['login']" :variant="$home ? 'inverse-outline' : 'secondary'" size="lg">{{ $labels['login_label'] }}</x-ui.button>
                    @endauth
                @endunless
                <x-ui.button :href="$marketingRoutes->home().'#pricing'" size="lg" x-on:click="leave()">{{ $labels['cta_label'] }}</x-ui.button>
            </div>
        </x-ui.container>
    </div>
</header>
