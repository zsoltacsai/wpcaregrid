{{--
    Accordion item. Must be used inside an element whose Alpine scope defines
    `active` (the open item's id or null).
--}}
@props(['id', 'question'])

<div {{ $attributes->merge(['class' => 'rounded-md border border-line bg-surface px-5']) }}>
    <h3>
        <button
            type="button"
            id="{{ $id }}-button"
            aria-controls="{{ $id }}-panel"
            aria-expanded="false"
            :aria-expanded="(active === '{{ $id }}').toString()"
            @click="active = active === '{{ $id }}' ? null : '{{ $id }}'"
            class="flex w-full items-center justify-between min-h-14 gap-6 rounded-sm py-4 text-left text-base font-semibold text-primary transition-colors hover:text-teal"
        >
            <span>{{ $question }}</span>
            <x-ui.icon
                name="chevron-down"
                class="size-5 text-teal transition-transform duration-200"
                x-bind:class="active === '{{ $id }}' && 'rotate-180'"
            />
        </button>
    </h3>
    <div
        id="{{ $id }}-panel"
        role="region"
        aria-labelledby="{{ $id }}-button"
        x-show="active === '{{ $id }}'"
        x-cloak
        class="pr-6 pb-5 text-[15px] leading-relaxed text-muted"
    >
        {{ $slot }}
    </div>
</div>
