<?php

namespace App\Mail;

use App\Models\BillingInvoice;
use App\Models\InvoiceTaxNote;
use App\Models\Subscription;
use Illuminate\Bus\Queueable;
use Illuminate\Mail\Mailable;
use Illuminate\Mail\Mailables\Content;
use Illuminate\Mail\Mailables\Envelope;
use Illuminate\Queue\SerializesModels;

/**
 * Owner notice for every paid subscription invoice while invoices are issued by hand (docs/PUBLIC_PURCHASE.md).
 * Always English (Owner area). It says what the invoice must carry, or that a person has to decide first, links to Owner Admin and never carries the customer's contact or billing data.
 */
class OwnerPaymentReceived extends Mailable
{
    use Queueable, SerializesModels;

    public function __construct(public readonly Subscription $subscription, public readonly BillingInvoice $invoice)
    {
        $this->locale('en');
    }

    public function envelope(): Envelope
    {
        return new Envelope(subject: __('emails.owner_payment_received.subject', [], 'en'));
    }

    public function content(): Content
    {
        $note = InvoiceTaxNote::query()->where('billing_invoice_id', $this->invoice->id)->first();

        return new Content(markdown: 'mail.owner_payment_received', with: [
            'amount' => $this->invoice->money('amount_paid')?->format() ?? '',
            'plan' => $this->subscription->product_type->label().' '.$this->subscription->planName(),
            'stripeInvoice' => (string) $this->invoice->stripe_invoice_id,
            'note' => $note,
            'reasons' => array_map(fn (string $reason) => __('owner.invoice_data.reasons.'.$reason, [], 'en'), (array) $note?->reasons),
            'url' => $note ? route('owner.billing.invoice-data.index', ['note' => $note->uuid]) : route('owner.customers.show', $this->subscription->customer),
        ]);
    }
}
