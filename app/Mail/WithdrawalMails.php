<?php

namespace App\Mail;

use App\Models\User;
use App\Models\WithdrawalStatement;
use Illuminate\Database\Eloquent\Collection;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Mail;
use Illuminate\Support\Facades\RateLimiter;

/**
 * Queues the receipt and the Owner notice of every withdrawal statement, each once. The public form must not flood an address
 * or the Owner, so there are limits. A statement over the limit waits, and `withdrawals:send-pending` later puts all waiting
 * ones together: one mail per address and one for the Owner. So a flood can neither hide a statement nor go on for days.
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
            ->orderBy('id')->limit(self::STATEMENTS_PER_MAIL)->lockForUpdate()->get()));

        $addresses = WithdrawalStatement::query()->whereNull('receipt_queued_at')
            ->selectRaw('LOWER(email) as address, MIN(id) as first_id')->groupByRaw('LOWER(email)')->orderBy('first_id')->pluck('address');
        foreach ($addresses as $address) {
            if (RateLimiter::remaining($this->key('receipts'), self::PER_HOUR) < 1) {
                break;
            }
            DB::transaction(fn () => $this->receipt(WithdrawalStatement::query()->whereNull('receipt_queued_at')
                ->whereRaw('LOWER(email) = ?', [$address])->orderBy('id')->limit(self::STATEMENTS_PER_MAIL)->lockForUpdate()->get()));
        }
    }

    /** @param Collection<int, WithdrawalStatement> $statements of one address */
    private function receipt(Collection $statements): void
    {
        if ($statements->isEmpty()) {
            return;
        }
        $email = $statements->first()->email;
        $address = 'receipt:'.hash('sha256', mb_strtolower($email));
        if (RateLimiter::remaining($this->key($address), self::RECEIPTS_PER_ADDRESS_PER_DAY) < 1
            || ! $this->take('receipts', self::PER_HOUR, 3600) || ! $this->take($address, self::RECEIPTS_PER_ADDRESS_PER_DAY, 86400)) {
            return;
        }
        Mail::to($email)->queue((new WithdrawalReceipt($statements))->afterCommit());
        $statements->each(fn (WithdrawalStatement $statement) => $statement->forceFill(['receipt_queued_at' => now()])->save());
    }

    /** @param Collection<int, WithdrawalStatement> $statements */
    private function ownerNotice(Collection $statements): void
    {
        $owners = User::query()->where('role', User::ROLE_OWNER)->whereNotNull('email_verified_at')
            ->whereDoesntHave('customer')->pluck('email')->all();
        if ($statements->isEmpty() || $owners === [] || ! $this->take('owner', self::PER_HOUR, 3600)) {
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
