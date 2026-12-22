@props(['content', 'steps'])

<x-ui.section tone="band" labelledby="verification-title" :lang="$content->fallbackLang()">
    <x-sections.heading id="verification-title" :eyebrow="$content['eyebrow']" :title="$content['title']" :lead="$content['description']" />

    <ol class="hp-flow mt-10 grid gap-7 lg:grid-cols-5 lg:gap-0">
        @foreach ($steps as $step)
            <li style="--i:{{ $loop->index }}">
                <span class="hp-node" aria-hidden="true"></span>
                <p class="font-mono text-xs text-mint">{{ __('home.verification.step_label', ['number' => sprintf('%02d', $loop->iteration)]) }}</p>
                <h3 class="mt-1 text-[17px] font-semibold text-on-dark">{{ $step['title'] }}</h3>
                <p class="mt-2 text-sm leading-relaxed text-on-dark/90">{{ $step['text'] }}</p>
                <p class="mt-2 flex items-center gap-1.5 font-mono text-[13px] text-mint"><x-ui.icon name="check" class="size-3.5" />{{ $step['result'] }}</p>
            </li>
        @endforeach
    </ol>
</x-ui.section>
