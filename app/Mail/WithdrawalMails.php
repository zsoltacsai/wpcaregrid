<?php

namespace App\Mail;

use App\Models\User;
use App\Models\WithdrawalStatement;
use Illuminate\Database\Eloquent\Collection;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Mail;
use Illuminate\Support\Facades\RateLimiter;
use LogicException;

/**
 * Queues the receipt and the Owner notice of every withdrawal statement, each once. The public form must not flood an address
 * or the Owner, so there are limits. A statement over the limit waits, and `withdrawals:send-pending` later puts all waiting
 * ones together: one mail per address and one for the Owner. The waiting ones have their own allowance, so new statements cannot
 * keep them waiting; every statement is on the Owner's list from the start.
 */
final class WithdrawalMails
{
    private const RECEIPTS_PER_ADDRESS_PER_DAY = 3;

    private const PER_HOUR = 30;

    private const STATEMENTS_PER_MAIL = 200;

    /** A new statement, inside the transaction that stores it. */
    public function send(WithdrawalStatement $statement): void
    {
        $this->receipt(new Collection([$statement]));
        $this->ownerNotice(new Collection([$statement]));
    }

    public function sendPending(): void
    {
        DB::transaction(fn () => $this->ownerNotice(WithdrawalStatement::query()->whereNull('owner_notice_queued_at')
            ->orderBy('id')->limit(self::STATEMENTS_PER_MAIL)->lockForUpdate()->get(), 'waiting-owner'));

        // Grouped here, not in SQL: the database collation takes "exámple.com" and "example.com" for the same address, and a
        // combined receipt would then carry one person's statement to another.
        $groups = WithdrawalStatement::query()->whereNull('receipt_queued_at')->orderBy('id')->toBase()->get(['id', 'email'])
            ->groupBy(fn (object $row) => strtolower($row->email));
        foreach ($groups as $rows) {
            if (RateLimiter::remaining($this->key('waiting-receipts'), self::PER_HOUR) < 1) {
                break;
            }
            DB::transaction(fn () => $this->receipt(WithdrawalStatement::query()->whereKey($rows->take(self::STATEMENTS_PER_MAIL)->pluck('id'))
                ->whereNull('receipt_queued_at')->orderBy('id')->lockForUpdate()->get(), 'waiting-receipts'));
        }
    }

    /** @param Collection<int, WithdrawalStatement> $statements of one address */
    private function receipt(Collection $statements, string $allowance = 'receipts'): void
    {
        if ($statements->isEmpty()) {
            return;
        }
        $email = $statements->first()->email;
        if ($statements->contains(fn (WithdrawalStatement $statement) => strtolower($statement->email) !== strtolower($email))) {
            throw new LogicException('A withdrawal receipt must carry the statements of one address only.');
        }
        // name+1@… and name+2@… reach the same mailbox, so they share one allowance. A plain address and a known customer keep
        // their own: made-up variants must not hold back a real receipt.
        $mailbox = mb_strtolower($email);
        if ($statements->every(fn (WithdrawalStatement $statement) => $statement->customer_id === null)) {
            $mailbox = preg_replace('/\+[^@]*(?=@)/', '+', $mailbox);
        }
        $address = 'receipt:'.hash('sha256', $mailbox);
        if (RateLimiter::remaining($this->key($address), self::RECEIPTS_PER_ADDRESS_PER_DAY) < 1
            || ! $this->take($allowance, self::PER_HOUR, 3600) || ! $this->take($address, self::RECEIPTS_PER_ADDRESS_PER_DAY, 86400)) {
            return;
        }
        Mail::to($email)->queue((new WithdrawalReceipt($statements))->afterCommit());
        $statements->each(fn (WithdrawalStatement $statement) => $statement->forceFill(['receipt_queued_at' => now()])->save());
    }

    /** @param Collection<int, WithdrawalStatement> $statements */
    private function ownerNotice(Collection $statements, string $allowance = 'owner'): void
    {
        $owners = User::query()->where('role', User::ROLE_OWNER)->whereNotNull('email_verified_at')
            ->whereDoesntHave('customer')->pluck('email')->all();
        if ($statements->isEmpty() || $owners === [] || ! $this->take($allowance, self::PER_HOUR, 3600)) {
            return;
        }
        Mail::to($owners)->queue((new WithdrawalReceivedOwner($statements))->afterCommit());
        $statements->each(fn (WithdrawalStatement $statement) => $statement->forceFill(['owner_notice_queued_at' => now()])->save());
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
