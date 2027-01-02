{{-- Contract text: $document['html'] is cleaned by HtmlSanitizer::cleanDocument(); every other value is escaped. --}}
<!DOCTYPE html>
<html lang="{{ app()->getLocale() }}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{ __('emails.order_confirmation.subject') }}</title>
<style>
body { margin: 0; padding: 24px 16px; background: #ffffff; color: #27313a; font-family: 'IBM Plex Sans', Arial, sans-serif; font-size: 15px; line-height: 1.5; }
main { max-width: 680px; margin: 0 auto; }
h1, h2, h3, h4 { color: #17212b; line-height: 1.3; }
h1 { font-size: 22px; } h2 { font-size: 18px; } h3 { font-size: 16px; } h4 { font-size: 15px; }
table { border-collapse: collapse; width: 100%; }
th, td { border: 1px solid #d9ddd8; padding: 6px 8px; text-align: left; vertical-align: top; }
section { margin-top: 32px; border-top: 2px solid #d9ddd8; }
a { color: #3d6a53; }
</style>
</head>
<body>
<main>
<h1>{{ __('emails.order_confirmation.subject') }}</h1>
<p>{{ __('emails.greeting', ['name' => $intent->first_name]) }}</p>
<p>{{ __('emails.order_confirmation.intro') }}</p>
<table>
@foreach ($rows as $label => $value)
<tr><th>{{ $label }}</th><td>{{ $value }}</td></tr>
@endforeach
</table>
<p>{{ __('emails.order_confirmation.renewal') }}
@if ($terminationUrl){{ __('emails.order_confirmation.cancel_online') }} <a href="{{ $terminationUrl }}">{{ $terminationUrl }}</a>@endif</p>
@if ($intent->early_start_requested_at)
<h2>{{ __('emails.order_confirmation.early_start') }}</h2>
<p>{{ __('checkout.legal.early_start') }}</p>
@endif
@if ($consumer)
<h2>{{ __('emails.order_confirmation.withdrawal') }}</h2>
<p>{{ __('emails.order_confirmation.withdrawal_text') }}
@if ($withdrawalUrl){{ __('emails.order_confirmation.withdrawal_online') }} <a href="{{ $withdrawalUrl }}">{{ $withdrawalUrl }}</a>@else{{ __('emails.order_confirmation.withdrawal_reply') }}@endif</p>
@endif
<p>{{ __('emails.order_confirmation.documents') }}</p>
<p>{{ __('emails.support') }}</p>
<p>{{ __('emails.signature') }}</p>
@foreach ($documents as $document)
<section>
<h1>{{ $document['title'] }}</h1>
{!! $document['html'] !!}
</section>
@endforeach
</main>
</body>
</html>
