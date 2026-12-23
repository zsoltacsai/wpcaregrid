<?php

namespace App\Mail;

use Illuminate\Bus\Queueable;
use Illuminate\Mail\Mailable;
use Illuminate\Mail\Mailables\Content;
use Illuminate\Mail\Mailables\Envelope;

/** Reminds the Owner of the monthly A60 list. English like every Owner mail; no buyer data. */
class EuSalesListDue extends Mailable
{
    use Queueable;

    public function __construct(public readonly string $month, public readonly int $invoices, public readonly int $missing)
    {
        $this->locale('en');
    }

    public function envelope(): Envelope
    {
        return new Envelope(subject: __('emails.eu_sales_list_due.subject', ['month' => $this->month], 'en'));
    }

    public function content(): Content
    {
        return new Content(markdown: 'mail.eu_sales_list_due', with: ['url' => route('owner.billing.eu-sales.index', ['month' => $this->month])]);
    }
}
