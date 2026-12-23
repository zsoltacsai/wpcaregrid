<?php

namespace App\Console\Commands;

use App\Jobs\Invoicing\AssessInvoiceTaxNoteJob;
use App\Models\InvoiceTaxNote;
use Illuminate\Console\Command;

final class CheckInvoiceTaxNotes extends Command
{
    protected $signature = 'billing:invoice-data:check {--limit=50}';

    protected $description = 'Ask again for the VAT numbers of payments whose invoice data is not known yet';

    public function handle(): int
    {
        $due = InvoiceTaxNote::query()->where('state', InvoiceTaxNote::CHECKING)->where('next_check_at', '<=', now())
            ->orderBy('next_check_at')->limit(max(1, min(200, (int) $this->option('limit'))))->pluck('id');
        $due->each(fn (int $id) => AssessInvoiceTaxNoteJob::dispatch($id));
        $this->components->info($due->count().' payment(s) queued.');

        return self::SUCCESS;
    }
}
