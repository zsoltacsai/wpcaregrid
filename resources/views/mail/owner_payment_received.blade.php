<x-mail::message>
{{ __('emails.owner_payment_received.intro', ['amount' => $amount, 'plan' => $plan]) }}

@if ($note?->state === 'decision')
{{ __('emails.owner_payment_received.decision') }}

@foreach ($reasons as $reason)
- {{ $reason }}
@endforeach
@elseif ($note?->state === 'checking')
{{ __('emails.owner_payment_received.checking') }}
@else
{{ __('emails.owner_payment_received.invoice') }}
@if ($note)

{{ $note->treatment?->invoiceText() ? __('emails.owner_payment_received.text', ['text' => $note->treatment->invoiceText(), 'code' => $note->treatment->szamlazzCode()]) : __('emails.owner_payment_received.text_other') }}
@endif
@endif

{{ __('emails.owner_payment_received.detail', ['invoice' => $stripeInvoice]) }}

<x-mail::button :url="$url" color="success">
{{ __($note ? 'emails.owner_payment_received.action_invoice' : 'emails.owner_payment_received.action') }}
</x-mail::button>

{{ __('emails.signature') }}
</x-mail::message>
