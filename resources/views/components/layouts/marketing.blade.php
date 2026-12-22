{{--
    seo: optional App\Content\ContentValues for this page's localized metadata.
    preview: a signed Owner draft preview, always rendered noindex.
    home: the homepage design (home.css, day/night switch, navy header and footer).
--}}
@props(['title' => null, 'description' => null, 'seo' => null, 'preview' => false, 'indexable' => false, 'localeForm' => null, 'home' => false, 'alternates' => [], 'structuredDataType' => null, 'faqs' => [], 'faqTitle' => null])

@php
    $analyticsAvailability = app(\App\Marketing\Analytics\MarketingAnalyticsPolicy::class)->forRequest(request());
    $analyticsPageFamily = request()->routeIs('home') ? 'home' : (request()->routeIs('pricing') ? 'pricing' : '');
    $analyticsPageTrackable = $indexable && ! $preview && $analyticsPageFamily !== '';
    $metadata = app(\App\Seo\MarketingMetadataFactory::class)->make(
        request(), $title, $description, $seo, $indexable, $preview, $alternates,
        $structuredDataType, $faqs, $faqTitle,
    );
    $stylesheet = $home ? 'resources/css/home.css' : 'resources/css/marketing.css';
@endphp

<!DOCTYPE html>
<html lang="{{ $metadata->locale }}"{!! $home ? ' data-theme="day"' : '' !!}>
    <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">

        <title>{{ $metadata->title }}</title>
        <meta name="description" content="{{ $metadata->description }}">
        <meta name="robots" content="{{ str_replace(',', ', ', $metadata->robots) }}">
        <link rel="canonical" href="{{ $metadata->canonical }}">
        @foreach ($metadata->alternates as $language => $url)
            <link rel="alternate" hreflang="{{ $language }}" href="{{ $url }}">
        @endforeach

        <meta property="og:type" content="website">
        <meta property="og:site_name" content="WP CareGrid">
        <meta property="og:title" content="{{ $metadata->openGraphTitle }}">
        <meta property="og:description" content="{{ $metadata->openGraphDescription }}">
        <meta property="og:url" content="{{ $metadata->canonical }}">
        <meta property="og:locale" content="{{ $metadata->openGraphLocale }}">
        @foreach ($metadata->openGraphAlternates as $locale)
            <meta property="og:locale:alternate" content="{{ $locale === 'hu' ? 'hu_HU' : 'en_US' }}">
        @endforeach
        @if ($metadata->socialImage)
            <meta property="og:image" content="{{ $metadata->socialImage }}">
        @endif
        <meta name="twitter:card" content="{{ $metadata->twitterCard }}">
        <meta name="twitter:title" content="{{ $metadata->openGraphTitle }}">
        <meta name="twitter:description" content="{{ $metadata->openGraphDescription }}">
        @if ($metadata->socialImage)
            <meta name="twitter:image" content="{{ $metadata->socialImage }}">
        @endif
        @if ($metadata->structuredData !== [])
            <script type="application/ld+json">@json($metadata->structuredData, JSON_HEX_TAG | JSON_HEX_APOS | JSON_HEX_AMP | JSON_HEX_QUOT | JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE)</script>
        @endif

        <meta name="theme-color" content="{{ $home ? '#17212b' : '#F6F6F2' }}">
        <link rel="icon" href="{{ asset('favicon.svg') }}" type="image/svg+xml">
        <link rel="icon" href="{{ asset('favicon-32x32.png') }}" type="image/png" sizes="32x32">
        <link rel="apple-touch-icon" href="{{ asset('apple-touch-icon.png') }}">

        @if ($home)
            {{-- Before the first paint: the visitor's saved choice, else the system setting (components/theme-toggle.js).
                 hp-defer: see components/deferred-sections.js. --}}
            <script nonce="{{ Vite::cspNonce() }}">(function(d){var t;try{t=localStorage.getItem('wp-caregrid.theme')}catch(e){}if(t!=='day'&&t!=='night')t=matchMedia('(prefers-color-scheme: dark)').matches?'night':'day';d.dataset.theme=t;if(!location.hash)d.classList.add('hp-defer')})(document.documentElement)</script>
            <link rel="preload" href="{{ Vite::asset('resources/fonts/inter-latin-hu-var.woff2') }}" as="font" type="font/woff2" crossorigin>
        @endif

        {{-- Public pages carry their small stylesheet inline, so the first paint waits for no extra request. --}}
        @if (Vite::isRunningHot())
            @vite([$stylesheet, 'resources/js/marketing.js'])
        @else
            <style>{!! Vite::content($stylesheet) !!}</style>
            @vite('resources/js/marketing.js')
        @endif
        @if ($home)
            {{-- Without JavaScript: FAQ answers and annual prices open, dead controls gone. The base layer is where app.css hides
                 x-cloak, and only a rule in the same layer can beat that !important. --}}
            <noscript><style>@layer base { .marketing-home main [x-cloak] { display: block !important; } .marketing-home [data-needs-js] { display: none !important; } }</style></noscript>
        @endif
    </head>
    <body @class(['min-h-screen', 'marketing-home' => $home])>
        <div
            data-marketing-analytics
            data-enabled="{{ $analyticsAvailability->enabled && $analyticsPageTrackable ? 'true' : 'false' }}"
            data-measurement-id="{{ $analyticsAvailability->enabled && $analyticsPageTrackable ? $analyticsAvailability->measurementId : '' }}"
            data-consent-version="{{ $analyticsAvailability->consentVersion }}"
            data-page-family="{{ $analyticsPageTrackable ? $analyticsPageFamily : '' }}"
            data-locale="{{ $metadata->locale }}"
            data-canonical-path="{{ parse_url($metadata->canonical, PHP_URL_PATH) }}"
            data-canonical-location="{{ $metadata->canonical }}"
            hidden
            aria-hidden="true"
        ></div>
        <a
            href="#main"
            class="sr-only rounded-sm bg-action px-4 py-2 text-sm font-medium text-on-action focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-[60]"
        >
            {{ __('home.skip_link') }}
        </a>

        @if ($preview)
            <p role="status" class="sticky top-0 z-[60] bg-warning-soft px-4 py-2 text-center text-sm font-medium text-warning-ink">
                {{ __('owner.content.preview_banner') }}
            </p>
        @endif

        <x-site.header :locale-form="$localeForm" :home="$home" />

        <main id="main" tabindex="-1" class="overflow-x-clip focus:outline-none">
            {{ $slot }}
        </main>

        @unless ($preview)
            <x-marketing.analytics-preferences />
        @endunless

        <x-site.footer :home="$home" />
    </body>
</html>
