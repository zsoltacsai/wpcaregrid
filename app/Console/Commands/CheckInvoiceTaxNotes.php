<?php

namespace App\Console\Commands;

use App\Invoicing\InvoiceTaxNotes;
use App\Jobs\Invoicing\AssessInvoiceTaxNoteJob;
use App\Models\InvoiceTaxNote;
use Illuminate\Console\Command;

final class CheckInvoiceTaxNotes extends Command
{
    protected $signature = 'billing:invoice-data:check {--limit=50} {--days=30 : also open invoice data for paid invoices of so many days that have none}';

    protected $description = 'Ask again for the VAT numbers of payments whose invoice data is not known yet';

    public function handle(InvoiceTaxNotes $notes): int
    {
        $notes->openMissing(max(1, min(800, (int) $this->option('days'))));
        $due = InvoiceTaxNote::query()->where('state', InvoiceTaxNote::CHECKING)->where('next_check_at', '<=', now())
            ->orderBy('next_check_at')->limit(max(1, min(200, (int) $this->option('limit'))))->pluck('id');
        // Moved on first, so a check that never ends cannot hold back the others.
        InvoiceTaxNote::query()->whereKey($due)->update(['next_check_at' => now()->addHour()]);
        $due->each(fn (int $id) => AssessInvoiceTaxNoteJob::dispatch($id));
        $this->components->info($due->count().' payment(s) queued.');

        return self::SUCCESS;
    }
}
