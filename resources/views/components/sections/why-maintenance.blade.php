@props(['content', 'problems'])

<x-ui.section tone="amber" labelledby="why-title" :lang="$content->fallbackLang()">
    <x-sections.heading id="why-title" :eyebrow="$content['eyebrow']" :title="$content['title']" :lead="$content['body']" tone="amber" />

    <ul class="mt-10 grid gap-5 lg:grid-cols-3">
        @foreach ($problems as $problem)
            <li><x-sections.card :icon="$problem['icon']" :title="$problem['title']" tone="amber">{{ $problem['text'] }}</x-sections.card></li>
        @endforeach
    </ul>
</x-ui.section>
