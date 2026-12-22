<?php

namespace App\Http\Controllers;

use App\Mail\WithdrawalMails;
use App\Models\Customer;
use App\Models\WithdrawalStatement;
use Illuminate\Contracts\View\View;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;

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
        foreach (['name', 'email', 'contract_reference'] as $field) {
            if (is_string($request->input($field))) {
                $request->merge([$field => trim(preg_replace('/\s+/u', ' ', $request->input($field)) ?? '')]);
            }
        }
        $data = $request->validate([
            'name' => ['required', 'string', 'max:150'],
            'email' => ['required', 'string', 'email:rfc', 'max:254'],
            'contract_reference' => ['required', 'string', 'max:200'],
        ], attributes: [
            'name' => __('withdrawal.name'), 'email' => __('withdrawal.email'), 'contract_reference' => __('withdrawal.contract'),
        ]);

        // The database also finds a lookalike address (accents are equal in its collation); only the exact one is this customer's.
        $email = Customer::normalizeEmail($data['email']);
        $customer = Customer::findByEmail($email);
        $customerId = $customer?->email === $email ? $customer->id : null;

        $statement = DB::transaction(function () use ($data, $mails, $customerId): WithdrawalStatement {
            $statement = WithdrawalStatement::create($data + [
                'locale' => app()->getLocale(),
                'customer_id' => $customerId,
                'received_at' => now(),
            ]);
            $mails->send($statement);

            return $statement;
        });

        return redirect()->route('withdrawal.create')->with('withdrawal_received', $statement->receivedAtLabel());
    }
}
