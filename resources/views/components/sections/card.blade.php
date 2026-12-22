{{-- Homepage card: icon tile, title and text under a coloured top rule. tone: teal | green | amber | blue --}}
@props(['icon', 'title', 'tone' => 'teal'])

<article data-reveal {{ $attributes->class(['hp-card h-full p-6', 'hp-'.$tone]) }}>
    <span class="hp-tile"><x-ui.icon :name="$icon" class="size-[22px]" /></span>
    <h3 class="mt-4 text-lg font-semibold">{{ $title }}</h3>
    <p class="mt-2 text-[15px] leading-relaxed text-muted">{{ $slot }}</p>
</article>
