@props(['content', 'metrics', 'sites', 'updates', 'licenses'])

<x-ui.section tone="navy" labelledby="dashboard-title" :lang="$content->fallbackLang()">
    <x-sections.heading id="dashboard-title" :eyebrow="$content['eyebrow']" :title="$content['title']" :lead="$content['description']" />

    <x-dashboard.dashboard-preview
        variant="full"
        :metrics="$metrics"
        :sites="$sites"
        :updates="$updates"
        :licenses="$licenses"
        :note="$content['demo_note']"
        class="mt-10"
        data-reveal
    />
</x-ui.section>
