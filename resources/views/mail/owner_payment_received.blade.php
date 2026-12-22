<x-mail::message>
{{ __('emails.owner_payment_received.intro', ['amount' => $amount, 'plan' => $plan]) }}

{{ __('emails.owner_payment_received.invoice') }}

{{ __('emails.owner_payment_received.detail', ['invoice' => $stripeInvoice]) }}

<x-mail::button :url="$url" color="success">
{{ __('emails.owner_payment_received.action') }}
</x-mail::button>

{{ __('emails.signature') }}
</x-mail::message>
