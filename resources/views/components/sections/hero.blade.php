@props(['content', 'trustIndicators', 'chips'])

@php
    $routes = app(\App\Localization\MarketingRoutes::class);
    // Where the three chips sit on the photo.
    $places = ['top-[16%] right-2 lg:-right-4', 'bottom-[24%] left-2 lg:-left-5', 'right-[10%] bottom-[5%] max-sm:hidden'];
@endphp

<section aria-labelledby="hero-title" class="hp-hero on-dark py-12 lg:pt-18 lg:pb-24" @if ($content->fallbackLang()) lang="{{ $content->fallbackLang() }}" @endif>
    <x-ui.container class="grid items-center gap-10 lg:grid-cols-[1.05fr_0.95fr] lg:gap-14">
        <div class="min-w-0">
            <p class="hp-eyebrow mb-4">{{ $content['eyebrow'] }}</p>

            <h1 id="hero-title" aria-label="{{ $content['title'] }}"><x-sections.letters :text="$content['title']" /></h1>

            <p class="hp-rise mt-5 max-w-[540px] text-base leading-relaxed text-on-navy-muted sm:text-lg">{{ $content['description'] }}</p>

            <div class="mt-8 flex flex-col gap-3 sm:flex-row sm:flex-wrap">
                <x-ui.button :href="$routes->localize($content->url('primary_cta_url'))" size="lg" icon="arrow-right">{{ $content['primary_cta_label'] }}</x-ui.button>
                <x-ui.button :href="$routes->localize($content->url('secondary_cta_url'))" variant="inverse-outline" size="lg">{{ $content['secondary_cta_label'] }}</x-ui.button>
            </div>

            <ul class="mt-8 flex flex-wrap gap-x-6 gap-y-3 text-sm text-on-navy-muted">
                @foreach ($trustIndicators as $indicator)
                    <li class="flex items-center gap-2">
                        <x-ui.icon :name="$indicator['icon']" class="size-4 text-teal-bright" />
                        {{ $indicator['label'] }}
                    </li>
                @endforeach
            </ul>
        </div>

        <div>
            <div class="relative">
                <div class="hp-photo">
                    <x-sections.photo name="server-racks" :widths="[480, 720, 1080]" :width="1080" :height="864" :alt="__('home.photos.server_racks')" sizes="(min-width: 1264px) 543px, (min-width: 1024px) 44vw, calc(100vw - 32px)" :lazy="false" />
                </div>
                @foreach ($chips as $chip)
                    <p @class(['hp-chip', $places[$loop->index]]) style="--delay:{{ 1100 + $loop->index * 200 }}ms" data-tone="{{ $chip['tone'] }}">
                        <span class="hp-dot" aria-hidden="true"></span>
                        <span>{{ $chip['label'] }}<small>{{ $chip['detail'] }}</small></span>
                    </p>
                @endforeach
            </div>
            <p class="mt-3 font-mono text-xs text-on-navy-muted">{{ __('dashboard.demo_label') }} · {{ __('home.photos.credit') }}: NOIRLab, CC BY 4.0</p>
        </div>
    </x-ui.container>
</section>
