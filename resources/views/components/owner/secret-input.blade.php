{{--
    Secret value input with a client-side Show/Hide toggle (Owner credential forms).

    The server never renders a value into this field (no old(), no stored value):
    it is always empty on load. The toggle only switches the input type between
    password and text with Alpine; nothing is sent to the server. The field is
    hidden again and emptied when the page is left or restored from the
    back/forward cache. Without JavaScript the button is not shown and the field
    stays type=password.
--}}
@props(['id', 'name' => 'value', 'label'])

<div
    class="block min-w-0 flex-1 text-sm font-medium"
    x-data="{ show: false }"
    @pagehide.window="show = false; $refs.secret.value = ''"
    @pageshow.window="show = false; if ($event.persisted) { $refs.secret.value = '' }"
    @submit.window="show = false"
>
    <label for="{{ $id }}">{{ $label }}</label>
    <div class="mt-1 flex gap-2">
        <input
            id="{{ $id }}"
            name="{{ $name }}"
            type="password"
            value=""
            x-ref="secret"
            :type="show ? 'text' : 'password'"
            {{ $attributes->merge(['autocomplete' => 'new-password', 'spellcheck' => 'false', 'maxlength' => '8192'])->class('block h-10 min-w-0 w-full rounded-sm border border-line-strong bg-surface px-3 font-mono text-sm text-ink') }}
        >
        <button
            type="button"
            hidden
            :hidden="false"
            data-secret-toggle
            @click="show = ! show"
            aria-pressed="false"
            aria-label="{{ __('owner.integrations.secret_toggle.show_label') }}"
            :aria-pressed="show ? 'true' : 'false'"
            :aria-label="show ? @js(__('owner.integrations.secret_toggle.hide_label')) : @js(__('owner.integrations.secret_toggle.show_label'))"
            x-text="show ? @js(__('owner.integrations.secret_toggle.hide')) : @js(__('owner.integrations.secret_toggle.show'))"
            class="h-10 shrink-0 rounded-sm border border-line-strong bg-surface px-3 text-sm font-medium text-ink hover:border-muted"
        >{{ __('owner.integrations.secret_toggle.show') }}</button>
    </div>
</div>
