@php
    // Plain-text part: nothing here is HTML, so values are printed as they are.
    $plain = fn (string $html) => trim(preg_replace("/\n{3,}/", "\n\n", html_entity_decode(strip_tags(preg_replace(
        ['/<a [^>]*href="(?:mailto:)?((?<=mailto:)[^"]+|https?:[^"]+)"[^>]*>(?!\1<)(.*?)<\/a>/s', '/<li>/', '/<\/t[hd]>\s*<t[hd]>/', '/<br\s*\/?>/', '/<\/(p|li|tr|h2|h3|h4|table|ul|ol|blockquote)>/'], ['$2 ($1)', '- ', ' | ', "\n", "\n"], $html)), ENT_QUOTES | ENT_HTML5, 'UTF-8')));
@endphp
{!! __('emails.greeting', ['name' => $intent->first_name]) !!}

{!! __('emails.order_confirmation.intro') !!}

@foreach ($rows as $label => $value)
{!! $label !!}: {!! $value !!}
@endforeach

{!! __('emails.order_confirmation.renewal') !!}{!! $terminationUrl ? ' '.__('emails.order_confirmation.cancel_online').' '.$terminationUrl : '' !!}

@if ($intent->early_start_requested_at)
{!! __('emails.order_confirmation.early_start') !!}
{!! __('checkout.legal.early_start') !!}

@endif
@if ($consumer)
{!! __('emails.order_confirmation.withdrawal') !!}
{!! __('emails.order_confirmation.withdrawal_text') !!} {!! $withdrawalUrl ? __('emails.order_confirmation.withdrawal_online').' '.$withdrawalUrl : __('emails.order_confirmation.withdrawal_reply') !!}

@endif
{!! __('emails.order_confirmation.documents') !!}

{!! __('emails.support') !!}

{!! __('emails.signature') !!}
@foreach ($documents as $document)

----------------------------------------
{!! $document['title'] !!}

{!! $plain($document['html']) !!}
@endforeach
