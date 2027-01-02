{{-- home: the homepage footer also credits the photos (licence and source: resources/images/home/CREDITS.md). --}}
@props(['home' => false])

@php
    $marketingRoutes = app(\App\Localization\MarketingRoutes::class);
    $site = \App\Content\HomepageContent::current();
    $columns = $site->footerColumns();
    $footer = $site->section('site.footer');
    $marketingOnly = config('marketing_release.profile', 'marketing_only') === 'marketing_only';
@endphp

<footer @class(['on-dark text-on-dark', 'bg-navy-deep' => $home, 'border-t border-dark-line bg-primary' => ! $home]) @if ($footer->fallbackLang()) lang="{{ $footer->fallbackLang() }}" @endif>
    <x-ui.container class="py-12 lg:py-16">
        <div class="grid gap-10 md:grid-cols-[1.4fr_repeat(3,1fr)] md:gap-8">
            <div>
                <a href="{{ $marketingRoutes->home() }}" class="inline-block rounded-sm" aria-label="{{ __('home.home_link') }}">
                    <x-brand.logo tone="dark" class="h-16" />
                </a>
                <p class="mt-4 text-sm text-on-dark">{{ $footer['description'] }}</p>
                <p class="mt-1 text-sm text-on-dark-muted">wpcaregrid.com</p>
            </div>

            @foreach ($columns as $column)
                <nav aria-labelledby="footer-{{ Str::slug($column['heading']) }}">
                    <h2 id="footer-{{ Str::slug($column['heading']) }}" class="text-xs font-semibold tracking-[0.12em] text-on-dark-muted uppercase">
                        {{ $column['heading'] }}
                    </h2>
                    <ul class="mt-4 space-y-3">
                        @foreach ($column['links'] as $link)
                            @if (! $marketingOnly || $link['href'] !== config('marketing.links.login'))
                                <li>
                                    <a href="{{ $link['href'] }}" class="rounded-sm text-sm text-on-dark transition-colors hover:text-white hover:underline hover:underline-offset-4">
                                        {{ $link['label'] }}
                                    </a>
                                </li>
                            @endif
                        @endforeach
                    </ul>
                </nav>
            @endforeach
        </div>

        <div class="mt-12 flex flex-col gap-2 border-t border-dark-line pt-6 text-sm text-on-dark-muted sm:flex-row sm:items-center sm:justify-between">
            <p>{{ __('home.footer.copyright', ['year' => now()->year]) }}</p>
            @if (app(\App\Release\PublicPurchase::class)->withdrawalFormReachable())
                <p><a href="{{ route('withdrawal.create') }}" class="rounded-sm text-on-dark underline underline-offset-4 hover:text-white">{{ __('withdrawal.title') }}</a></p>
                <p><a href="{{ route('termination.create') }}" class="rounded-sm text-on-dark underline underline-offset-4 hover:text-white">{{ __('termination.link') }}</a></p>
            @endif
            <p>{{ $footer['descriptor'] }}</p>
        </div>

        @if ($home)
            <p class="mt-4 text-xs leading-relaxed text-on-dark-muted">
                {{ __('home.photos.credits') }}:
                <a class="underline underline-offset-2 hover:text-white" href="https://commons.wikimedia.org/wiki/File:NOIRLab_HQ_Server_Racks_(6V6A0375-CC).jpg" rel="noopener">NOIRLab/NSF/AURA/T. Slovinský</a>
                (<a class="underline underline-offset-2 hover:text-white" href="https://creativecommons.org/licenses/by/4.0/" rel="license noopener">CC BY 4.0</a>, {{ __('home.photos.modified') }});
                Dan Davison, Nataliya Vaitkevich (Pexels).
            </p>
        @endif
    </x-ui.container>
</footer>
