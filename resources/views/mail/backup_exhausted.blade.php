<x-mail::message>
{{ __('emails.greeting', ['name' => $name]) }}

{{ trans_choice('emails.backup_exhausted.intro', $attempts, ['host' => $host, 'attempts' => $attempts]) }}

{{ __('emails.backup_exhausted.period', ['period' => $period]) }}

{{ __('emails.backup_exhausted.body') }}

<x-mail::button :url="$url" color="success">
{{ __('emails.backup_exhausted.action') }}
</x-mail::button>

{{ __('emails.support') }}

{{ __('emails.signature') }}
</x-mail::message>
