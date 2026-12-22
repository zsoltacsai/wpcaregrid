{{--
    A single plan (App\Pricing\PlanOffer). Renders every billing interval;
    Alpine shows the selected one. The button carries only the logical
    selection; the checkout resolves the price again on the server.
    home: homepage card (coloured rule, h4 title). Its button always leads to the
    contact section: at launch every subscription starts with getting in touch.
--}}
@use('App\Pricing\BillingInterval')
@props(['offer', 'defaultInterval', 'currency' => null, 'freeMonthsLabel' => null, 'home' => false])

@php
    $plan = $offer->plan;
    $checkoutUrl = fn (BillingInterval $interval) => route('checkout.show', [
        'product' => $plan->productType->value,
        'plan' => $plan->tier->value,
        'interval' => $interval->value,
    ]);
    $savings = $offer->annualSavings();
    // The sentence states "ten monthly fees, two months free": shown only while the catalogue says so.
    $annualIsTenMonths = $offer->price(BillingInterval::Annual)->money->amount === 10 * $offer->price(BillingInterval::Monthly)->money->amount;
    $heading = $home ? 'h4' : 'h2';
    $tone = ['basic' => 'teal', 'business' => 'green', 'secure' => 'blue'][$plan->tier->value];
    $selfService = ! $home && (config('marketing_release.profile', 'marketing_only') === 'invitation_beta'
        || (config('marketing_release.profile') === 'production_owner' && app(\App\Release\ProductionPilot::class)->enabled()));
@endphp

<article
    aria-labelledby="plan-{{ $plan->id() }}"
    @class([
        'relative flex h-full flex-col rounded-lg border bg-surface p-6 md:p-4 lg:p-8' => ! $home,
        'hp-card flex h-full flex-col p-6 md:p-4 lg:p-7 hp-'.$tone => $home,
        'border-accent shadow-raised ring-1 ring-accent' => $plan->highlighted,
        'border-line' => ! $plan->highlighted,
    ])
    @if ($home) data-reveal @endif
>
    <header class="flex flex-wrap items-start justify-between gap-x-4 gap-y-2 md:max-lg:gap-x-1">
        <{{ $heading }} id="plan-{{ $plan->id() }}" class="text-xl font-semibold">{{ $plan->name }}</{{ $heading }}>
        @if ($plan->badge)
            <span class="inline-flex h-6 items-center rounded-full bg-action px-2.5 text-xs md:max-lg:px-1.5 md:max-lg:text-[11px] font-medium whitespace-nowrap text-on-action">
                {{ $plan->badge }}
            </span>
        @endif
    </header>
    <p @class(['mt-2 text-sm text-muted', 'md:min-h-[4.5rem] lg:min-h-[3.75rem]' => $home])>{{ $plan->description }}</p>

    <div class="mt-6 min-h-[96px] border-t border-line pt-6">
        @foreach (BillingInterval::cases() as $interval)
            @php $price = $offer->price($interval); @endphp
            <div
                x-show="interval === '{{ $interval->value }}'"
                @if ($interval !== $defaultInterval) x-cloak @endif
                data-price="{{ $interval->value }}"
            >
                <p class="flex flex-wrap items-baseline gap-x-2">
                    <span class="text-[36px] leading-none font-semibold tracking-[-0.02em] text-primary lg:text-[40px]">{{ $price->money->format() }}</span>
                    <span class="text-sm text-muted">/ {{ $interval->unit() }}</span>
                </p>

                @if ($interval === BillingInterval::Monthly)
                    <p class="mt-3 text-sm text-muted">{{ __('pricing.billed_monthly') }}</p>
                @elseif ($home && $annualIsTenMonths)
                    <p class="mt-3 text-sm text-muted">{{ __('pricing.annual_note') }}</p>
                @else
                    <p class="mt-3 flex flex-wrap items-center gap-2 text-sm text-ink">
                        @if ($freeMonthsLabel && $savings->isPositive())
                            <x-ui.status-badge tone="positive">{{ $freeMonthsLabel }}</x-ui.status-badge>
                            <span>{{ __('pricing.save', ['amount' => $savings->format()]) }}</span>
                        @else
                            <span class="text-muted">{{ __('pricing.billed_annually') }}</span>
                        @endif
                    </p>
                @endif
            </div>
        @endforeach
    </div>

    @if ($selfService)
        <x-ui.button
            :href="$checkoutUrl($defaultInterval)"
            x-bind:href="interval === 'annual' ? '{{ $checkoutUrl(BillingInterval::Annual) }}' : '{{ $checkoutUrl(BillingInterval::Monthly) }}'"
            :variant="$plan->highlighted ? 'primary' : 'secondary'"
            size="lg"
            class="mt-6 w-full"
            data-marketing-plan
            data-product-type="{{ $plan->productType->value }}"
            data-plan-tier="{{ $plan->tier->value }}"
            x-bind:data-billing-interval="interval"
        >
            {{ $plan->cta ?? __('pricing.choose', ['plan' => $plan->name]) }}<span class="sr-only"> ({{ $plan->productType->label() }})</span>
        </x-ui.button>
    @else
        <x-ui.button
            :href="$home ? '#contact' : config('marketing.links.contact', 'mailto:contact@zsoltacsai.com')"
            :variant="$plan->highlighted ? 'primary' : 'secondary'"
            size="lg"
            class="mt-6 w-full"
            data-marketing-plan
            data-product-type="{{ $plan->productType->value }}"
            data-plan-tier="{{ $plan->tier->value }}"
            x-bind:data-billing-interval="interval"
        >
            {{ __('pricing.contact_for_plan') }}<span class="sr-only"> ({{ $plan->productType->label() }})</span>
        </x-ui.button>
    @endif

    <ul class="mt-6 space-y-3 text-sm">
        @if ($offer->previousPlan)
            <li class="flex gap-3">
                <x-ui.icon name="check" class="mt-0.5 size-4 text-accent-ink" />
                <span>{{ __('pricing.everything_in', ['plan' => $offer->previousPlan->name]) }}</span>
            </li>
        @endif
        @foreach ($offer->highlightedFeatures() as $feature)
            <li class="flex gap-3">
                <x-ui.icon name="check" class="mt-0.5 size-4 text-accent-ink" />
                <span>{{ $feature }}</span>
            </li>
        @endforeach
    </ul>
</article>
