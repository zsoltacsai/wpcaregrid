{{-- The typed values stand in one-line HTML blocks: Markdown is not interpreted there, and a zero-width joiner after . and : keeps mail
    programs from turning a typed address into a link in a mail that carries our name. --}}
@php($plain = fn (string $value) => preg_replace('/[.:]/u', "$0\u{2060}", $value))
<x-mail::message>
{{ __($texts.'.intro') }}

@foreach ($statements as $statement)
<p><strong>{{ __($statement->kind.'.statement') }}</strong></p>
@foreach ($statement->contentLines() as $label => $value)
<p>{{ $label }}: {{ $value === $statement->email ? $value : $plain($value) }}</p>
@endforeach
@if ($statement->isTermination())
@if ($forOwner ?? false)
<p>{{ __('emails.termination_received_owner.'.($statement->customer_id ? 'matched' : 'not_matched')) }}</p>
@endif
<p>{{ __('termination.ends') }}: {{ $statement->endLabel() }}</p>
@endif
<p>{{ __($statement->kind.'.received_at') }}: {{ $statement->receivedAtLabel() }}</p>

@endforeach

{{ __($texts.'.next') }}

{{ __('emails.signature') }}
</x-mail::message>
