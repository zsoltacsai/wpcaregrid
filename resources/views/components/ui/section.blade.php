{{--
    Page section with consistent vertical rhythm.
    tone: canvas | surface; homepage only: navy | band | amber | blue
    spacing: default | compact
--}}
@props(['tone' => 'canvas', 'spacing' => 'default', 'labelledby' => null])

@php
    $tones = [
        'canvas' => 'bg-canvas',
        'surface' => 'bg-surface border-y border-line',
        'navy' => 'on-dark bg-navy text-on-dark',
        'band' => 'hp-band on-dark',
        'amber' => 'bg-amber-soft',
        'blue' => 'bg-blue-soft',
    ];

    $spacings = [
        'default' => 'py-16 sm:py-20 lg:py-24',
        'compact' => 'py-12 lg:py-16',
    ];
@endphp

<section
    {{ $attributes->merge(['class' => $spacings[$spacing].' '.$tones[$tone]]) }}
    @if ($labelledby) aria-labelledby="{{ $labelledby }}" @endif
>
    <x-ui.container>
        {{ $slot }}
    </x-ui.container>
</section>
