<?php

namespace App\Http\Controllers;

use App\Mail\WithdrawalReceipt;
use App\Mail\WithdrawalReceivedOwner;
use App\Models\Customer;
use App\Models\User;
use App\Models\WithdrawalStatement;
use Illuminate\Contracts\View\View;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Facades\Mail;
use Illuminate\Support\Facades\RateLimiter;

/**
 * The consumer's online withdrawal form (45/2014. (II. 26.) Korm. rendelet, 22. § (1a)-(1c)). Usable without signing in.
 * It records the statement, e-mails a receipt with its content and time, and tells the Owner. Refund and cancellation stay
 * manual Owner steps. The answer never says whether the e-mail belongs to a customer.
 */
final class WithdrawalController extends Controller
{
    /** The form is public, so it must not become a way to flood an address or the Owner. The statement itself is always stored. */
    private const RECEIPTS_PER_ADDRESS_PER_DAY = 3;

    private const MAILS_PER_HOUR = 30;

    public function create(Request $request): View
    {
        return view('pages.withdrawal', ['customer' => $request->user()?->customer, 'receivedAt' => null]);
    }

    public function store(Request $request): RedirectResponse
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

        $statement = DB::transaction(function () use ($data): WithdrawalStatement {
            $statement = WithdrawalStatement::create($data + [
                'locale' => app()->getLocale(),
                'customer_id' => Customer::findByEmail(Customer::normalizeEmail($data['email']))?->id,
                'received_at' => now(),
            ]);
            if ($this->mayMail('receipt:'.hash('sha256', mb_strtolower($statement->email)), self::RECEIPTS_PER_ADDRESS_PER_DAY, 86400)
                && $this->mayMail('receipts', self::MAILS_PER_HOUR, 3600)) {
                Mail::to($statement->email)->queue((new WithdrawalReceipt($statement))->afterCommit());
            }
            $owners = User::query()->where('role', User::ROLE_OWNER)->whereNotNull('email_verified_at')
                ->whereDoesntHave('customer')->pluck('email')->all();
            if ($owners !== [] && $this->mayMail('owner', self::MAILS_PER_HOUR, 3600)) {
                Mail::to($owners)->queue((new WithdrawalReceivedOwner($statement))->afterCommit());
            }

            return $statement;
        });

        return redirect()->route('withdrawal.create')->with('withdrawal_received', $statement->receivedAtLabel());
    }

    private function mayMail(string $key, int $limit, int $seconds): bool
    {
        if (RateLimiter::attempt('withdrawal-mail:'.$key, $limit, fn () => true, $seconds)) {
            return true;
        }
        Log::warning('Withdrawal statement stored without an e-mail: limit reached.', ['limit' => str_contains($key, ':') ? 'address' : $key]);

        return false;
    }
}
