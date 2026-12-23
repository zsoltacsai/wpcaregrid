<?php

namespace App\Jobs\Invoicing;

use App\Invoicing\InvoiceTaxNotes;
use App\Models\InvoiceTaxNote;
use Illuminate\Bus\Queueable;
use Illuminate\Contracts\Queue\ShouldBeUnique;
use Illuminate\Contracts\Queue\ShouldQueue;
use Illuminate\Foundation\Bus\Dispatchable;
use Illuminate\Queue\InteractsWithQueue;

/** One attempt; a note that is still being checked is taken up again by `billing:invoice-data:check`. */
class AssessInvoiceTaxNoteJob implements ShouldBeUnique, ShouldQueue
{
    use Dispatchable, InteractsWithQueue, Queueable;

    public int $tries = 1;

    public int $timeout = 60;

    public int $uniqueFor = 300;

    public function __construct(public readonly int $noteId) {}

    public function uniqueId(): string
    {
        return (string) $this->noteId;
    }

    public function handle(InvoiceTaxNotes $notes): void
    {
        $note = InvoiceTaxNote::query()->find($this->noteId);
        if ($note) {
            $notes->assess($note);
        }
    }
}
