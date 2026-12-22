@props(['content', 'licenses'])

@php
    $styles = [
        'valid' => ['check', 'bg-green-soft text-green-ink'],
        'expired' => ['alert-triangle', 'bg-rose-soft text-rose'],
        'not_available' => ['minus', 'bg-subtle text-ink'],
    ];
@endphp

<x-ui.section labelledby="licenses-title" :lang="$content->fallbackLang()">
    <div class="grid items-start gap-10 lg:grid-cols-2 lg:gap-16">
        <div>
            <x-sections.heading id="licenses-title" :eyebrow="$content['eyebrow']" :title="$content['title']" :lead="$content['description']" tone="amber" />

            <div class="mt-6 grid gap-3 text-[15px] leading-relaxed text-ink">
                <p class="border-l-[3px] border-amber pl-4">{{ $content['limitation'] }}</p>
                <p class="border-l-[3px] border-amber pl-4">{{ $content['disclaimer'] }}</p>
            </div>
        </div>

        <div data-reveal>
            <x-ui.demo-label />
            <ul class="mt-3 grid gap-3.5">
                @foreach ($licenses as $license)
                    @php [$icon, $style] = $styles[$license['state']]; @endphp
                    <li class="flex items-start justify-between gap-4 rounded-md border border-line bg-surface px-5 py-4">
                        <div class="min-w-0">
                            <p class="font-semibold text-primary">{{ $license['name'] }}</p>
                            <p class="mt-0.5 font-mono text-xs text-muted">{{ $license['site'] }}</p>
                            @if ($license['state'] === 'expired')
                                <p class="mt-2 text-sm text-ink"><strong class="font-semibold">{{ __('dashboard.license_notice.action_title') }}</strong> {{ __('dashboard.license_notice.action_text') }}</p>
                            @endif
                        </div>
                        <span class="inline-flex shrink-0 items-center gap-1.5 rounded-full px-2.5 py-1 text-[13px] font-semibold {{ $style }}">
                            <x-ui.icon :name="$icon" class="size-3.5" />{{ __("connector.licenses.{$license['state']}") }}
                        </span>
                    </li>
                @endforeach
            </ul>
        </div>
    </div>
</x-ui.section>
