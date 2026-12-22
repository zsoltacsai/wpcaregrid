{{-- Closing call to action and the contact section: the plan cards link here (#contact). --}}
@props(['content'])

@php
    $secondaryUrl = $content->url('secondary_url');
    $secondaryParts = parse_url($secondaryUrl) ?: [];
    $secondaryHost = strtolower((string) ($secondaryParts['host'] ?? ''));
    $secondaryPath = rtrim((string) ($secondaryParts['path'] ?? ''), '/');
    if ($secondaryPath === '/contact' && ($secondaryHost === '' || in_array($secondaryHost, ['wpcaregrid.com', 'www.wpcaregrid.com'], true))) {
        $secondaryUrl = config('marketing.links.contact');
    }
@endphp

<x-ui.section id="contact" labelledby="cta-title" class="pt-0! sm:pt-0! lg:pt-0!" :lang="$content->fallbackLang()">
    <div class="hp-band on-dark grid items-center gap-8 rounded-lg px-6 py-10 sm:px-12 sm:py-14 lg:grid-cols-[1fr_auto]" data-reveal>
        <div class="max-w-2xl">
            <h2 id="cta-title" class="hp-title">{{ $content['title'] }}</h2>
            <p class="mt-3 text-[17px] leading-relaxed text-on-dark/90">{{ $content['description'] }}</p>
        </div>

        <div class="flex flex-col gap-3 sm:flex-row">
            <a href="{{ app(\App\Localization\MarketingRoutes::class)->localize($secondaryUrl) }}" class="inline-flex h-12 items-center justify-center rounded-sm bg-on-dark px-6 text-[15px] font-semibold text-on-light hover:bg-white">{{ $content['secondary_label'] }}</a>
            <x-ui.button :href="app(\App\Localization\MarketingRoutes::class)->localize($content->url('primary_url'))" variant="inverse-outline" size="lg">{{ $content['primary_label'] }}</x-ui.button>
        </div>
    </div>
</x-ui.section>
