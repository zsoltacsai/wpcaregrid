<?php

namespace App\Console\Commands;

use App\Mail\WithdrawalMails;
use App\Models\WithdrawalStatement;
use Illuminate\Console\Command;

final class SendPendingWithdrawalMails extends Command
{
    protected $signature = 'withdrawals:send-pending';

    protected $description = 'Queue the withdrawal receipts and Owner notices that were over the mail limit';

    public function handle(WithdrawalMails $mails): int
    {
        $mails->sendPending();
        $this->components->info(WithdrawalStatement::query()->mailPending()->count().' statement(s) still waiting for a mail.');

        return self::SUCCESS;
    }
}
