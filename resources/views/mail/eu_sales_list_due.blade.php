<x-mail::message>
{{ __('emails.eu_sales_list_due.intro', ['month' => $month, 'count' => $invoices]) }}

@if ($missing > 0)
{{ __('emails.eu_sales_list_due.missing', ['count' => $missing]) }}

@endif
<x-mail::button :url="$url" color="success">
{{ __('emails.eu_sales_list_due.action') }}
</x-mail::button>

{{ __('emails.signature') }}
</x-mail::message>
