@props(["title", "lead", "area"])
{{-- Second sign-in step for the owner and operator areas: one plain page, no navigation. --}}
<!DOCTYPE html>
<html lang="{{ str_replace('_', '-', app()->getLocale()) }}">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta name="robots" content="noindex, nofollow">
    <title>{{ __('staff_mfa.meta_title', ['page' => $title]) }}</title>
    <meta name="theme-color" content="#17212B">
    <link rel="icon" href="{{ asset('favicon.svg') }}" type="image/svg+xml">
    @vite(['resources/css/console.css'])
</head>
<body class="flex min-h-screen flex-col bg-primary px-4 py-10 font-sans text-ink antialiased">
    <main class="m-auto w-full max-w-[460px]">
        <div class="on-dark mb-6 flex items-center justify-between gap-4 text-on-dark">
            <x-brand.logo tone="dark" :descriptor="false" class="h-7" />
            <span class="font-mono text-[11px] tracking-[0.12em] text-on-dark-muted uppercase">{{ $area }}</span>
        </div>
        <div class="rounded-md border border-line bg-surface p-6 sm:p-8">
            <h1 class="text-xl font-semibold text-primary">{{ $title }}</h1>
            <p class="mt-1 text-sm text-muted">{{ $lead }}</p>
            {{ $slot }}
        </div>
    </main>
</body>
</html>
