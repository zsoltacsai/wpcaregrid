<x-staff-mfa.layout :title="__('staff_mfa.setup_title')" :lead="__('staff_mfa.setup_lead')" :area="$area">
    {{-- Server-rendered inline SVG (App\Support\QrCode): no script, no remote image, nothing but numbers and fixed markup. --}}
    <figure class="mt-5 flex flex-col items-center gap-2" data-testid="mfa-qr">
        {!! $qr !!}
        <figcaption class="text-sm text-muted">{{ __('staff_mfa.setup_qr') }}</figcaption>
    </figure>
    <dl class="mt-5 grid gap-3 text-sm">
        <div>
            <dt class="text-muted">{{ __('staff_mfa.setup_key') }}</dt>
            <dd class="mt-1 font-mono text-base break-all text-primary" data-testid="mfa-secret">{{ $secret }}</dd>
        </div>
        <div>
            <dt class="text-muted">{{ __('staff_mfa.setup_uri') }}</dt>
            <dd class="mt-1 font-mono text-xs break-all text-muted">{{ $uri }}</dd>
        </div>
    </dl>
    <form method="POST" action="{{ route($guard.'.mfa.setup.store') }}" class="mt-6 grid gap-5" novalidate>
        @csrf
        <x-form.field name="code" type="text" :label="__('staff_mfa.code')" autocomplete="one-time-code" inputmode="numeric" required autofocus />
        <x-ui.button type="submit" size="lg" class="w-full">{{ __('staff_mfa.setup_confirm') }}</x-ui.button>
    </form>
    <p class="mt-4 text-sm"><a href="{{ $loginRoute }}">{{ __('staff_mfa.cancel') }}</a></p>
</x-staff-mfa.layout>
