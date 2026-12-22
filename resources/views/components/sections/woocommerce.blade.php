@props(['content', 'flow'])

@php
    // Only these pages are checked today; the rest of the purchase flow is planned (lang home.faq.items.woocommerce).
    $checked = ['product', 'cart'];
@endphp

<x-ui.section tone="blue" labelledby="woocommerce-title" :lang="$content->fallbackLang()">
    <div class="grid items-center gap-10 lg:grid-cols-2 lg:gap-16">
        <div class="min-w-0">
            <x-sections.heading id="woocommerce-title" :eyebrow="$content['eyebrow']" :title="$content['title']" :lead="$content['description']" tone="blue" />

            <ol class="mt-6 flex flex-wrap gap-2.5" aria-labelledby="woocommerce-title">
                @foreach ($flow as $step)
                    <li @class(['inline-flex items-center gap-2 rounded-full border bg-surface px-3.5 py-2 text-sm font-medium text-primary', 'border-line' => in_array($step['key'], $checked, true), 'border-dashed border-line-strong' => ! in_array($step['key'], $checked, true)])>
                        <span class="font-mono text-xs text-blue" aria-hidden="true">{{ sprintf('%02d', $loop->iteration) }}</span>
                        {{ $step['title'] }}
                        @unless ($loop->last)<x-ui.icon name="arrow-right" class="size-3.5 text-blue" />@endunless
                    </li>
                @endforeach
            </ol>

            <x-ui.button href="#pricing-woocommerce" variant="secondary" size="lg" icon="arrow-right" class="mt-7 max-w-full max-sm:h-auto max-sm:min-h-12 max-sm:w-full max-sm:px-4 max-sm:py-2 max-sm:whitespace-normal">{{ $content['cta_label'] }}</x-ui.button>
        </div>

        <div class="hp-card hp-blue min-w-0" data-reveal>
            <div class="aspect-video overflow-hidden">
                <x-sections.photo name="webshop-cart" :widths="[480, 720, 1000]" :width="1000" :height="563" :alt="__('home.photos.webshop_cart')" sizes="(min-width: 1264px) 568px, (min-width: 1024px) 45vw, calc(100vw - 32px)" />
            </div>
            <div class="p-6">
                <div class="flex flex-wrap items-center justify-between gap-3">
                    <h3 class="text-base font-semibold">{{ __('home.services.items.functional.title') }}</h3>
                    <x-ui.demo-label />
                </div>
                <dl class="mt-3">
                    @foreach ($flow as $step)
                        <div class="hp-check-row">
                            <dt>{{ $step['title'] }}</dt>
                            @if (in_array($step['key'], $checked, true))
                                <dd class="font-mono text-[13px] text-green-ink">{{ __('home.verification.steps.check.result') }}</dd>
                            @else
                                <dd class="font-mono text-[13px] text-amber-ink">{{ __('home.woocommerce.planned') }}</dd>
                            @endif
                        </div>
                    @endforeach
                </dl>
            </div>
        </div>
    </div>
</x-ui.section>
