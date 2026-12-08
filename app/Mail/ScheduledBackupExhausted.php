<?php

namespace App\Mail;

use App\Models\Website;
use Illuminate\Bus\Queueable;
use Illuminate\Contracts\Queue\ShouldQueue;
use Illuminate\Mail\Mailable;
use Illuminate\Mail\Mailables\Content;
use Illuminate\Mail\Mailables\Envelope;
use Illuminate\Queue\SerializesModels;

/**
 * Tells a customer that the scheduled backup of one of their own websites used up its retries and
 * that no verified backup exists for that period. In the language saved on their login. Carries the
 * website's host, the period and the attempt count only: no storage detail, path, credential or other tenant data.
 */
class ScheduledBackupExhausted extends Mailable implements ShouldQueue
{
    use Queueable, SerializesModels;

    /** The customer the website belonged to when the mail was queued. */
    public readonly int $customerId;

    public function __construct(public readonly Website $website, public readonly string $period, public readonly int $attempts)
    {
        $this->customerId = (int) $website->customer_id;
        $this->locale($website->customer->mailLocale());
        $this->afterCommit();
    }

    /**
     * Resolved at send time: the website is reloaded by the queue. If it was transferred to another customer in the
     * meantime, the previous customer is not greeted with the new customer's name and nothing is sent.
     */
    public function send($mailer)
    {
        if ((int) $this->website->customer_id !== $this->customerId) {
            return null;
        }

        return parent::send($mailer);
    }

    public function envelope(): Envelope
    {
        return new Envelope(subject: __('emails.backup_exhausted.subject'));
    }

    public function content(): Content
    {
        return new Content(markdown: 'mail.backup_exhausted', with: [
            'name' => $this->website->customer->first_name,
            'host' => $this->website->host(),
            'period' => $this->period,
            'attempts' => $this->attempts,
            'url' => route('account.websites.backups.index', $this->website),
        ]);
    }
}
