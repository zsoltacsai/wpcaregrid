<x-layouts.owner :title="__('owner.billing_markers.title')">
    <x-operator.page-header :title="__('owner.billing_markers.title')" :lead="__('owner.billing_markers.lead')" />

    <nav class="mb-4 flex flex-wrap gap-4 text-sm" aria-label="{{ __('owner.billing_markers.filter') }}">
        @foreach (['open', 'acknowledged', 'resolved', 'all'] as $option)
            <a class="{{ $filter === $option ? 'font-semibold text-primary' : 'underline' }}" href="{{ route('owner.billing.markers.index', ['status' => $option]) }}">
                {{ __('owner.billing_markers.filters.'.$option) }}@if ($option !== 'all') ({{ $counts[$option] ?? 0 }})@endif
            </a>
        @endforeach
    </nav>

    @if ($markers->isEmpty())
        <p class="rounded-md border border-line bg-surface p-6 text-sm text-muted">{{ __('owner.billing_markers.empty') }}</p>
    @else
        <div class="grid gap-3">
            @foreach ($markers as $marker)
                <x-owner.billing-marker :marker="$marker" />
            @endforeach
        </div>
        <div class="mt-4">{{ $markers->links() }}</div>
    @endif
</x-layouts.owner>
