{{-- Homepage pricing: both product lines under one monthly/annual switch. The pricing page uses sections/pricing. --}}
@props(['intro', 'catalog'])

<x-ui.section id="pricing" labelledby="pricing-title" :lang="$intro->fallbackLang()">
    <x-sections.heading id="pricing-title" :eyebrow="$intro['eyebrow']" :title="$intro['title']" :lead="$intro['description']" />

    <x-pricing.table :catalog="$catalog" stacked class="mt-10" />
</x-ui.section>
