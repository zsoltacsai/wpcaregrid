<?php

namespace App\Console\Commands;

use App\Invoicing\EuSalesList;
use App\Mail\EuSalesListDue;
use App\Models\AdminAuditEvent;
use App\Models\User;
use App\Owner\AdminAudit;
use Illuminate\Console\Command;
use Illuminate\Support\Carbon;
use Illuminate\Support\Facades\Mail;

final class RemindEuSalesList extends Command
{
    protected $signature = 'billing:eu-sales:remind';

    protected $description = 'Remind the Owner once a month of the list for the A60 report, when there is something on it';

    public function handle(EuSalesList $list): int
    {
        // Same switch as the payment notice. From the 3rd to the 20th, so a day without a scheduler loses nothing.
        $day = Carbon::now('Europe/Budapest')->day;
        if (config('mail.notices.owner_payment') !== true || $day < 3 || $day > 20) {
            return self::SUCCESS;
        }
        $month = EuSalesList::dueMonth();
        [$invoices, $missing] = [$list->invoices($month)->count(), $list->missing($month)];
        $owners = User::verifiedOwnerEmails();
        $sent = AdminAuditEvent::query()->where('event', 'billing_tax.eu_sales_reminded')->where('subject_key', $month->format('Y-m'))->exists();
        if ($invoices + $missing === 0 || $owners === [] || $sent) {
            return self::SUCCESS;
        }
        // Noted after sending: a failed or killed run is repeated the next day.
        Mail::to($owners)->send(new EuSalesListDue($month->format('Y-m'), $invoices, $missing));
        AdminAudit::record(null, 'billing_tax.eu_sales_reminded', 'eu_sales_list', $month->format('Y-m'));

        return self::SUCCESS;
    }
}
