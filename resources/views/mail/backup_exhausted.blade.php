<x-mail::message>
{{ __('emails.greeting', ['name' => $name]) }}

{{ __('emails.backup_exhausted.intro', ['host' => $host, 'attempts' => $attempts]) }}

{{ __('emails.backup_exhausted.period', ['period' => $period]) }}

{{ __('emails.backup_exhausted.body') }}

<x-mail::button :url="$url" color="success">
{{ __('emails.backup_exhausted.action') }}
</x-mail::button>

{{ __('emails.support') }}

{{ __('emails.signature') }}
</x-mail::message>
