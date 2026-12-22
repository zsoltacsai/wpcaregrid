@props(['content', 'faqs'])

<x-ui.section id="faq" labelledby="faq-title" :lang="$content->fallbackLang()">
    @php
        $contactUrl = $content->url('contact_url');
        $contactParts = parse_url($contactUrl) ?: [];
        $contactHost = strtolower((string) ($contactParts['host'] ?? ''));
        $contactPath = rtrim((string) ($contactParts['path'] ?? ''), '/');
        if ($contactPath === '/contact' && ($contactHost === '' || in_array($contactHost, ['wpcaregrid.com', 'www.wpcaregrid.com'], true))) {
            $contactUrl = config('marketing.links.contact');
        }
    @endphp
    <x-sections.heading id="faq-title" :eyebrow="$content['eyebrow']" :title="$content['title']" />

    <div x-data="{ active: null }" class="mt-10 grid max-w-[860px] gap-3">
        @foreach ($faqs as $faq)
            <x-faq.faq-item id="faq-{{ $loop->iteration }}" :question="$faq['question']">
                {{-- Sanitised in HomepageContent::faqs() (HtmlSanitizer: paragraphs, emphasis, lists, safe links). --}}
                {!! $faq['answer'] !!}
            </x-faq.faq-item>
        @endforeach
    </div>

    <p class="mt-6 text-[15px] text-muted">
        {{ $content['contact_prompt'] }}
        <a href="{{ app(\App\Localization\MarketingRoutes::class)->localize($contactUrl) }}" class="rounded-sm font-semibold text-teal underline underline-offset-4">{{ $content['contact_label'] }}</a>
    </p>
    <x-ui.button :href="app(\App\Localization\MarketingRoutes::class)->localize($contactUrl)" size="lg" icon="arrow-right" class="mt-6 max-sm:h-auto max-sm:min-h-12 max-sm:py-2 max-sm:whitespace-normal max-[359px]:px-4">{{ filled($content['cta_label']) ? $content['cta_label'] : __('home.faq.cta') }}</x-ui.button>
</x-ui.section>
