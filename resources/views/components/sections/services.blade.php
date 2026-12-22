@props(['content', 'services'])

@php $tones = ['updates' => 'teal', 'backups' => 'green', 'security' => 'blue', 'functional' => 'amber']; @endphp

<x-ui.section id="services" labelledby="services-title" :lang="$content->fallbackLang()">
    <x-sections.heading id="services-title" :eyebrow="__('home.nav.services')" :title="$content['title']" />

    <ul class="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
        @foreach ($services as $service)
            <li><x-sections.card :icon="$service['icon']" :title="$service['title']" :tone="$tones[$service['key']]">{{ $service['text'] }}</x-sections.card></li>
        @endforeach
    </ul>
</x-ui.section>
