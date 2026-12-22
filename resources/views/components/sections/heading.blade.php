{{-- Homepage section heading: eyebrow in the section's tone, title and optional lead. --}}
@props(['id', 'eyebrow' => null, 'title', 'lead' => null, 'tone' => 'teal'])

<div {{ $attributes->class(['max-w-[680px]', 'hp-'.$tone]) }}>
    @if (filled($eyebrow))
        <p class="hp-eyebrow mb-3">{{ $eyebrow }}</p>
    @endif
    <h2 id="{{ $id }}" class="hp-title">{{ $title }}</h2>
    @if (filled($lead))
        <p class="mt-4 text-[17px] leading-relaxed text-muted in-[.on-dark]:text-on-dark/90">{{ $lead }}</p>
    @endif
</div>
