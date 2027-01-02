<?php

namespace App\Http\Controllers;

use App\Mail\WithdrawalMails;
use App\Models\Customer;
use App\Models\Subscription;
use App\Models\WithdrawalStatement;
use Illuminate\Contracts\View\View;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Arr;
use Illuminate\Support\Facades\DB;
use Illuminate\Validation\Rule;

/**
 * The consumer's online withdrawal form (45/2014. (II. 26.) Korm. rendelet, 22. § (1a)-(1c)). Usable without signing in.
 * It records the statement, e-mails a receipt with its content and time, and tells the Owner. Refund and cancellation stay
 * manual Owner steps. The answer never says whether the e-mail belongs to a customer.
 */
final class WithdrawalController extends Controller
{
    public function create(Request $request): View
    {
        return view('pages.withdrawal', ['customer' => $request->user()?->customer, 'receivedAt' => null]);
    }

    public function store(Request $request, WithdrawalMails $mails): RedirectResponse
    {
        $statement = $this->record($request, $mails, WithdrawalStatement::WITHDRAWAL);

        return redirect()->route('withdrawal.create')->with('withdrawal_received', $statement->receivedAtLabel());
    }

    /** The termination form (§ 312k BGB). The confirmation shows the whole statement again, so that it can be saved with its time. */
    public function createTermination(Request $request): View
    {
        if ($request->query->has('new')) {
            $request->session()->forget('termination_received');
        }
        // A refused second termination must show its errors, never the confirmation of the first one.
        $uuid = $request->session()->has('errors') ? null : $request->session()->get('termination_received');

        return view('pages.termination', [
            'customer' => $request->user()?->customer,
            // A reload or a language switch must not take the statement away before it is saved; on a shared computer it must not stay.
            'statement' => is_string($uuid) ? WithdrawalStatement::query()->where('kind', WithdrawalStatement::TERMINATION)
                ->where('uuid', $uuid)->where('received_at', '>=', now()->subMinutes(15))->first() : null,
        ]);
    }

    public function storeTermination(Request $request, WithdrawalMails $mails): RedirectResponse
    {
        $statement = $this->record($request, $mails, WithdrawalStatement::TERMINATION, [
            'type' => ['required', Rule::in(['ordinary', 'for_cause'])],
            'reason' => ['nullable', 'string', 'max:500'],
            'end_on' => ['nullable', 'date_format:Y-m-d', 'after_or_equal:'.now('Europe/Budapest')->toDateString(), 'before:2100-01-01'],
        ], ['type' => __('termination.type'), 'reason' => __('termination.reason'), 'end_on' => __('termination.end')]);

        $request->session()->put('termination_received', $statement->uuid);

        return redirect()->route('termination.create');
    }

    /**
     * @param  array<string, array<int, mixed>>  $rules
     * @param  array<string, string>  $labels
     */
    private function record(Request $request, WithdrawalMails $mails, string $kind, array $rules = [], array $labels = []): WithdrawalStatement
    {
        foreach (['name', 'email', 'contract_reference', 'reason'] as $field) {
            if (is_string($request->input($field))) {
                $request->merge([$field => trim(preg_replace('/\s+/u', ' ', $request->input($field)) ?? '')]);
            }
        }
        $data = $request->validate([
            'name' => ['required', 'string', 'max:150'],
            'email' => ['required', 'string', 'email:rfc', 'max:254'],
            'contract_reference' => ['required', 'string', 'max:200'],
        ] + $rules, attributes: [
            'name' => __($kind.'.name'), 'email' => __($kind.'.email'), 'contract_reference' => __($kind.'.contract'),
        ] + $labels);

        // The database also finds a lookalike address (accents are equal in its collation); only the exact one is this customer's.
        $email = Customer::normalizeEmail($data['email']);
        $customer = Customer::findByEmail($email);
        $customer = $customer?->email === $email ? $customer : null;
        $termination = $kind === WithdrawalStatement::TERMINATION ? [
            'for_cause' => $data['type'] === 'for_cause',
            'reason' => $data['reason'] ?? null,
            'requested_end_on' => $data['end_on'] ?? null,
            'period_ends_on' => $this->onlyPeriodEnd($customer),
        ] : [];

        return DB::transaction(function () use ($data, $termination, $mails, $kind, $customer): WithdrawalStatement {
            $statement = WithdrawalStatement::create(Arr::only($data, ['name', 'email', 'contract_reference']) + $termination + [
                'kind' => $kind,
                'locale' => app()->getLocale(),
                'customer_id' => $customer?->id,
                'received_at' => now(),
            ]);
            $mails->send($statement);

            return $statement;
        });
    }

    /** With several running subscriptions nobody can tell from the typed text which one is meant; the Owner answers then. */
    private function onlyPeriodEnd(?Customer $customer): ?string
    {
        $running = $customer?->subscriptions()->get()
            ->reject(fn (Subscription $subscription) => $subscription->isInternal() || $subscription->status->hasEnded());

        $only = $running?->count() === 1 ? $running->first() : null;
        // Stripe moves the period on even when the renewal was not paid.
        $end = $only?->status->grantsAccess() ? $only->current_period_end : null;

        return $end?->isFuture() ? $end->copy()->timezone('Europe/Budapest')->toDateString() : null;
    }
}
