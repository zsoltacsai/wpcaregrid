<x-mail::message>
{{ trans_choice('emails.backup_exhausted_owner.intro', $attempts, ['host' => $host, 'attempts' => $attempts]) }}

{{ __('emails.backup_exhausted_owner.detail', ['uuid' => $uuid, 'period' => $period]) }}

<x-mail::button :url="$url" color="success">
{{ __('emails.backup_exhausted_owner.action') }}
</x-mail::button>

{{ __('emails.signature') }}
</x-mail::message>
