<x-staff-mfa.layout :title="__('staff_mfa.challenge_title')" :lead="__('staff_mfa.challenge_lead')" :area="$area">
    <form method="POST" action="{{ route($guard.'.mfa.verify') }}" class="mt-6 grid gap-5" novalidate>
        @csrf
        <x-form.field name="code" type="text" :label="__('staff_mfa.code')" autocomplete="one-time-code" inputmode="text" required autofocus />
        <x-ui.button type="submit" size="lg" class="w-full">{{ __('staff_mfa.verify') }}</x-ui.button>
    </form>
    <p class="mt-4 text-sm"><a href="{{ $loginRoute }}">{{ __('staff_mfa.cancel') }}</a></p>
</x-staff-mfa.layout>
