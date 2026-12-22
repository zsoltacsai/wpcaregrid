<?php

namespace App\Mail;

use App\Models\User;
use App\Models\WithdrawalStatement;
use Illuminate\Support\Facades\Mail;
use Illuminate\Support\Facades\RateLimiter;

/**
 * Queues the receipt and the Owner notice of a withdrawal statement, each once. The public form must not flood an address or
 * the Owner, so there are limits; a mail over the limit is not lost, `withdrawals:send-pending` queues it later.
 */
final class WithdrawalMails
{
    private const RECEIPTS_PER_ADDRESS_PER_DAY = 3;

    private const PER_HOUR = 30;

    public function send(WithdrawalStatement $statement): void
    {
        $address = 'receipt:'.hash('sha256', mb_strtolower($statement->email));
        if ($statement->receipt_queued_at === null && RateLimiter::remaining($this->key($address), self::RECEIPTS_PER_ADDRESS_PER_DAY) > 0
            && $this->take('receipts', self::PER_HOUR, 3600) && $this->take($address, self::RECEIPTS_PER_ADDRESS_PER_DAY, 86400)) {
            Mail::to($statement->email)->queue((new WithdrawalReceipt($statement))->afterCommit());
            $statement->forceFill(['receipt_queued_at' => now()])->save();
        }

        if ($statement->owner_notice_queued_at !== null) {
            return;
        }
        $owners = User::query()->where('role', User::ROLE_OWNER)->whereNotNull('email_verified_at')
            ->whereDoesntHave('customer')->pluck('email')->all();
        if ($owners !== [] && $this->take('owner', self::PER_HOUR, 3600)) {
            Mail::to($owners)->queue((new WithdrawalReceivedOwner($statement))->afterCommit());
            $statement->forceFill(['owner_notice_queued_at' => now()])->save();
        }
    }

    private function take(string $key, int $limit, int $seconds): bool
    {
        return (bool) RateLimiter::attempt($this->key($key), $limit, fn () => true, $seconds);
    }

    private function key(string $key): string
    {
        return 'withdrawal-mail:'.$key;
    }
}
