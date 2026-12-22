{{--
    Application-window chrome for dashboard previews. Always shows the demo
    label so preview data is never mistaken for real customer data.
    tone: light | dark (title bar)
--}}
@props(['title', 'caption', 'label' => null, 'tone' => 'light'])

<figure {{ $attributes->merge(['class' => 'overflow-hidden rounded-lg border border-line bg-surface shadow-raised']) }}>
    <figcaption class="sr-only">{{ $caption }}</figcaption>

    <div @class(['flex items-center justify-between gap-4 px-4 py-3 sm:px-6', 'bg-navy-deep' => $tone === 'dark', 'border-b border-line bg-canvas' => $tone !== 'dark'])>
        <div class="flex min-w-0 items-center gap-3">
            <x-brand.icon class="size-6" />
            <p @class(['truncate text-sm font-medium', 'text-on-dark' => $tone === 'dark', 'text-primary' => $tone !== 'dark'])>{{ $title }}</p>
        </div>
        <x-ui.demo-label :text="$label ?? __('dashboard.demo_label')" />
    </div>

    {{ $slot }}
</figure>
