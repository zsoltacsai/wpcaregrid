<?php

namespace App\Console\Commands;

use App\Mail\WithdrawalMails;
use App\Models\WithdrawalStatement;
use Illuminate\Console\Command;
use Illuminate\Support\Facades\DB;

final class SendPendingWithdrawalMails extends Command
{
    protected $signature = 'withdrawals:send-pending';

    protected $description = 'Queue the withdrawal receipts and Owner notices that were over the mail limit';

    public function handle(WithdrawalMails $mails): int
    {
        // Bounded: far more than one hour's mail limit, oldest first (the Owner's 14 days run from the receipt of the statement).
        foreach (WithdrawalStatement::query()->mailPending()->orderBy('id')->limit(500)->pluck('id') as $id) {
            DB::transaction(function () use ($id, $mails): void {
                $statement = WithdrawalStatement::query()->whereKey($id)->lockForUpdate()->first();
                if ($statement !== null) {
                    $mails->send($statement);
                }
            });
        }
        $this->components->info(WithdrawalStatement::query()->mailPending()->count().' statement(s) still waiting for a mail.');

        return self::SUCCESS;
    }
}
