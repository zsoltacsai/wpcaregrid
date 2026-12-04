<x-staff-mfa.layout :title="__('staff_mfa.recovery_title')" :lead="__('staff_mfa.recovery_lead')" :area="$area">
    <ul class="mt-5 grid grid-cols-2 gap-2 font-mono text-base text-primary" data-testid="recovery-codes">
        @foreach ($codes as $code)
            <li>{{ $code }}</li>
        @endforeach
    </ul>
    <a href="{{ $home }}" class="mt-6 inline-block text-sm underline underline-offset-4">{{ __('staff_mfa.recovery_continue') }}</a>
</x-staff-mfa.layout>
