@props(['content', 'steps'])

@php $tones = ['teal', 'green', 'blue']; @endphp

<x-ui.section id="how-it-works" tone="surface" labelledby="how-title" :lang="$content->fallbackLang()">
    <x-sections.heading id="how-title" :eyebrow="$content['eyebrow']" :title="$content['title']" tone="green" />

    <ol class="mt-10 grid gap-10 lg:grid-cols-3 lg:gap-5">
        @foreach ($steps as $step)
            <li data-reveal @class(['relative', 'hp-'.$tones[$loop->index % 3]])>
                <span class="hp-step-number" aria-hidden="true">{{ $loop->iteration }}</span>
                @unless ($loop->last)<span class="hp-step-line hidden lg:block" aria-hidden="true"></span>@endunless
                <h3 class="mt-5 text-lg font-semibold">{{ $step['title'] }}</h3>
                <p class="mt-2 max-w-[60ch] text-[15px] leading-relaxed text-muted">{{ $step['text'] }}</p>
            </li>
        @endforeach
    </ol>
</x-ui.section>
