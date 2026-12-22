{{-- The typed values stand in one-line HTML blocks: Markdown is not interpreted there, so nobody can send links in our name. --}}
<x-mail::message>
{{ __($texts.'.intro') }}

<p><strong>{{ __('withdrawal.statement') }}</strong></p>
<p>{{ __('withdrawal.name') }}: {{ $statement->name }}</p>
<p>{{ __('withdrawal.email') }}: {{ $statement->email }}</p>
<p>{{ __('withdrawal.contract') }}: {{ $statement->contract_reference }}</p>
<p>{{ __('withdrawal.received_at') }}: {{ $statement->receivedAtLabel() }}</p>

{{ __($texts.'.next') }}

{{ __('emails.signature') }}
</x-mail::message>
