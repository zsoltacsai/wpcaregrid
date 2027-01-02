{{-- Public termination form (§ 312k BGB): reachable without signing in, and it asks for nothing beyond what the statute lists. --}}
<x-layouts.marketing locale-form="termination-form" :title="__('termination.title').' | WP CareGrid'" :description="__('termination.lead')">
    <section class="py-10 sm:py-12 lg:py-16" aria-labelledby="termination-title">
        <x-ui.container class="max-w-[720px]">
            <h1 id="termination-title" class="text-[28px] leading-[1.15] font-semibold tracking-[-0.015em] sm:text-[32px]">{{ __('termination.title') }}</h1>
            @if ($statement)
                <div role="status" class="mt-6 rounded-lg border border-accent bg-accent-soft p-6">
                    <p class="font-semibold text-primary">{{ __('termination.done') }}</p>
                    <p class="mt-2 text-sm text-ink">{{ __('termination.done_next') }}</p>
                </div>
                <div class="mt-6 rounded-lg border border-line bg-surface p-6">
                    <h2 class="font-semibold text-primary">{{ __('termination.statement') }}</h2>
                    <p class="mt-2 text-sm text-ink">{{ __('termination.declaration') }}</p>
                    <dl class="mt-4 grid gap-x-4 gap-y-2 text-sm sm:grid-cols-[200px_minmax(0,1fr)]">
                        @foreach ($statement->contentLines() as $label => $value)
                            <dt class="text-muted">{{ $label }}</dt><dd class="break-words whitespace-pre-line text-ink">{{ $value }}</dd>
                        @endforeach
                        {{-- Not the customer's real period: whoever typed the address may be somebody else. --}}
                        <dt class="text-muted">{{ __('termination.ends') }}</dt><dd class="text-ink">{{ $statement->endLabel(false) }}</dd>
                        <dt class="text-muted">{{ __('termination.received_at') }}</dt><dd class="text-ink">{{ $statement->receivedAtLabel() }}</dd>
                    </dl>
                </div>
                <p class="mt-6 text-sm"><a href="{{ route('termination.create', ['new' => 1]) }}" class="text-link underline">{{ __('termination.another') }}</a></p>
            @else
                <p class="mt-3 text-base text-muted">{{ __('termination.lead') }}</p>
                <form id="termination-form" method="POST" action="{{ route('termination.store') }}" class="mt-8 grid gap-5 rounded-lg border border-line bg-surface p-6 sm:p-8" novalidate>
                    @csrf
                    <p class="text-sm text-ink">{{ __('termination.declaration') }}</p>
                    <x-form.field name="contract_reference" :label="__('termination.contract')" :hint="__('termination.contract_hint')" required maxlength="200" />
                    <x-form.field name="name" :label="__('termination.name')" :value="$customer?->fullName()" autocomplete="name" required maxlength="150" />
                    <x-form.field name="email" type="email" :label="__('termination.email')" :hint="__('termination.email_hint')" :value="$customer?->email" autocomplete="email" required maxlength="254" />
                    <fieldset>
                        <legend class="text-sm font-medium text-primary">{{ __('termination.type') }}</legend>
                        @foreach (['ordinary', 'for_cause'] as $type)
                            <label class="mt-3 flex items-start gap-3 text-sm text-ink">
                                <input type="radio" name="type" value="{{ $type }}" @checked(old('type', 'ordinary') === $type) class="mt-0.5 size-4 accent-action">
                                <span>{{ __('termination.'.$type) }}<span class="mt-0.5 block text-xs text-muted">{{ __('termination.'.$type.'_hint') }}</span></span>
                            </label>
                        @endforeach
                        @error('type')<p class="mt-2 text-sm text-danger-ink">{{ $message }}</p>@enderror
                    </fieldset>
                    <x-form.field name="reason" :label="__('termination.reason')" optional maxlength="500" />
                    <x-form.field name="end_on" type="date" :label="__('termination.end')" :hint="__('termination.end_hint')" optional />
                    <x-ui.button type="submit" size="lg" class="w-full sm:w-auto sm:justify-self-start">{{ __('termination.confirm') }}</x-ui.button>
                </form>
                <p class="mt-6 text-sm text-muted">{{ __('termination.withdrawal_hint') }} <a href="{{ route('withdrawal.create') }}" class="text-link underline">{{ __('withdrawal.title') }}</a></p>
            @endif
        </x-ui.container>
    </section>
</x-layouts.marketing>
