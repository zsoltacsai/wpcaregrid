{{-- Consumer withdrawal form. The title and the button wording are prescribed (45/2014. Korm. rendelet, 22. § (1b)). --}}
<x-layouts.marketing locale-form="withdrawal-form" :title="__('withdrawal.title').' | WP CareGrid'" :description="__('withdrawal.lead')">
    <section class="py-10 sm:py-12 lg:py-16" aria-labelledby="withdrawal-title">
        <x-ui.container class="max-w-[720px]">
            <h1 id="withdrawal-title" class="text-[28px] leading-[1.15] font-semibold tracking-[-0.015em] sm:text-[32px]">{{ __('withdrawal.title') }}</h1>
            @if (session('withdrawal_received'))
                <div role="status" class="mt-6 rounded-lg border border-accent bg-accent-soft p-6">
                    <p class="font-semibold text-primary">{{ __('withdrawal.done') }}</p>
                    <p class="mt-2 text-sm text-ink">{{ __('withdrawal.received_at') }}: {{ session('withdrawal_received') }}</p>
                    <p class="mt-2 text-sm text-ink">{{ __('withdrawal.done_next') }}</p>
                </div>
            @else
                <p class="mt-3 text-base text-muted">{{ __('withdrawal.lead') }}</p>
                <form id="withdrawal-form" method="POST" action="{{ route('withdrawal.store') }}" class="mt-8 grid gap-5 rounded-lg border border-line bg-surface p-6 sm:p-8" novalidate>
                    @csrf
                    <p class="text-sm text-ink">{{ __('withdrawal.declaration') }}</p>
                    <x-form.field name="contract_reference" :label="__('withdrawal.contract')" :hint="__('withdrawal.contract_hint')" required maxlength="200" />
                    <x-form.field name="name" :label="__('withdrawal.name')" :value="$customer?->fullName()" autocomplete="name" required maxlength="150" />
                    <x-form.field name="email" type="email" :label="__('withdrawal.email')" :hint="__('withdrawal.email_hint')" :value="$customer?->email" autocomplete="email" required maxlength="254" />
                    <x-ui.button type="submit" size="lg" class="w-full sm:w-auto sm:justify-self-start">{{ __('withdrawal.confirm') }}</x-ui.button>
                </form>
            @endif
        </x-ui.container>
    </section>
</x-layouts.marketing>
