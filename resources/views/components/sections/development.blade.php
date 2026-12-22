@props(['content', 'services'])

@php
    $contactUrl = $content->url('cta_url');
    $contactParts = parse_url($contactUrl) ?: [];
    $contactHost = strtolower((string) ($contactParts['host'] ?? ''));
    $contactPath = rtrim((string) ($contactParts['path'] ?? ''), '/');
    if ($contactPath === '/contact' && ($contactHost === '' || in_array($contactHost, ['wpcaregrid.com', 'www.wpcaregrid.com'], true))) {
        $contactUrl = config('marketing.links.contact');
    }
    $tones = ['plugins' => 'teal', 'api' => 'green', 'woocommerce' => 'blue', 'automation' => 'amber'];
@endphp

<x-ui.section id="custom-development" labelledby="development-title" :lang="$content->fallbackLang()">
    <x-sections.heading id="development-title" :eyebrow="$content['eyebrow']" :title="$content['title']" :lead="$content['description']" tone="blue" />

    <figure class="hp-photo-band mt-10" data-reveal>
        <x-sections.photo name="code-screen" :widths="[480, 720, 1000]" :width="1000" :height="625" :alt="__('home.photos.code_screen')" sizes="(min-width: 1264px) 1200px, calc(100vw - 32px)" />
        <figcaption class="absolute bottom-4 left-4 rounded-full bg-navy-deep/85 px-3 py-1.5 text-[13px] font-medium text-on-dark">{{ __('home.photos.credit') }}: Dan Davison / Pexels</figcaption>
    </figure>

    <ul class="mt-5 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
        @foreach ($services as $service)
            <li><x-sections.card :icon="$service['icon']" :title="$service['title']" :tone="$tones[$service['key']]">{{ $service['text'] }}</x-sections.card></li>
        @endforeach
    </ul>

    @if (filled($content['note']))
        <p class="mt-7 max-w-[720px] text-sm text-muted">{{ $content['note'] }}</p>
    @endif

    <x-ui.button :href="app(\App\Localization\MarketingRoutes::class)->localize($contactUrl)" size="lg" icon="arrow-right" class="mt-6">{{ $content['cta_label'] }}</x-ui.button>
</x-ui.section>
