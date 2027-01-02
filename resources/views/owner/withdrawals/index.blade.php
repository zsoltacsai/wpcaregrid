<x-layouts.owner :title="__('owner.withdrawals.title')">
    <x-operator.page-header :title="__('owner.withdrawals.title')" :lead="__('owner.withdrawals.lead')" />

    @if ($statements->isEmpty())
        <p class="rounded-md border border-line bg-surface p-6 text-sm text-muted">{{ __('owner.withdrawals.empty') }}</p>
    @else
        <div class="grid gap-3">
            @foreach ($statements as $statement)
                <article class="min-w-0 rounded-md border border-line bg-surface p-4">
                    <p class="text-xs text-muted">{{ __('owner.withdrawals.kind_'.$statement->kind) }}</p>
                    <h2 class="font-semibold break-words text-primary">{{ $statement->name }} · {{ $statement->email }}</h2>
                    <dl class="mt-2 grid grid-cols-[minmax(0,140px)_minmax(0,1fr)] gap-x-3 gap-y-1 text-xs">
                        <dt class="text-muted">{{ __('owner.withdrawals.contract') }}</dt><dd class="break-words">{{ $statement->contract_reference }}</dd>
                        <dt class="text-muted">{{ __('owner.withdrawals.received') }}</dt><dd>{{ $statement->receivedAtLabel() }}</dd>
                        @if ($statement->isTermination())
                            <dt class="text-muted">{{ __('owner.withdrawals.type') }}</dt><dd>{{ __('termination.'.($statement->for_cause ? 'for_cause' : 'ordinary')) }}</dd>
                            @if ($statement->reason)
                                <dt class="text-muted">{{ __('owner.withdrawals.reason') }}</dt><dd class="break-words">{{ $statement->reason }}</dd>
                            @endif
                            <dt class="text-muted">{{ __('owner.withdrawals.ends') }}</dt><dd>{{ $statement->endLabel() }}</dd>
                        @else
                            <dt class="text-muted">{{ __('owner.withdrawals.deadline') }}</dt><dd>{{ $statement->refundDeadline() }}</dd>
                        @endif
                        <dt class="text-muted">{{ __('owner.withdrawals.customer') }}</dt>
                        <dd class="break-words">
                            @if ($statement->customer)
                                <a href="{{ route('owner.customers.show', $statement->customer) }}" class="text-primary hover:underline">{{ $statement->customer->fullName() }}</a>
                            @else
                                {{ __('owner.withdrawals.no_customer') }}
                            @endif
                        </dd>
                        <dt class="text-muted">{{ __('owner.withdrawals.receipt') }}</dt><dd>{{ $statement->receipt_queued_at ? __('owner.withdrawals.receipt_queued') : __('owner.withdrawals.receipt_waiting') }}</dd>
                    </dl>
                </article>
            @endforeach
        </div>

        <div class="mt-4">{{ $statements->links() }}</div>
    @endif
</x-layouts.owner>
