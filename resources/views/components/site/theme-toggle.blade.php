{{-- Homepage day/night switch (resources/js/components/theme-toggle.js). --}}
<button
    type="button"
    data-theme-toggle
    data-needs-js
    aria-pressed="false"
    {{ $attributes->class('inline-flex size-11 shrink-0 items-center justify-center rounded-sm border border-on-dark/20 text-on-dark transition-colors hover:border-teal-bright') }}
>
    <span class="sr-only">{{ __('home.theme.night') }}</span>
    <x-ui.icon name="sun" class="hp-sun size-5" />
    <x-ui.icon name="moon" class="hp-moon size-5" />
</button>
