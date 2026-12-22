{{-- The typed values stand in one-line HTML blocks: Markdown is not interpreted there, and a zero-width joiner after . and : keeps mail
    programs from turning a typed address into a link in a mail that carries our name. --}}
@php($plain = fn (string $value) => preg_replace('/[.:]/u', "$0\u{2060}", $value))
<x-mail::message>
{{ __($texts.'.intro') }}

@foreach ($statements as $statement)
<p><strong>{{ __('withdrawal.statement') }}</strong></p>
<p>{{ __('withdrawal.name') }}: {{ $plain($statement->name) }}</p>
<p>{{ __('withdrawal.email') }}: {{ $statement->email }}</p>
<p>{{ __('withdrawal.contract') }}: {{ $plain($statement->contract_reference) }}</p>
<p>{{ __('withdrawal.received_at') }}: {{ $statement->receivedAtLabel() }}</p>

@endforeach

{{ __($texts.'.next') }}

{{ __('emails.signature') }}
</x-mail::message>
