<?php

namespace App\Mail;

use App\Models\Website;
use Illuminate\Bus\Queueable;
use Illuminate\Contracts\Queue\ShouldQueue;
use Illuminate\Mail\Mailable;
use Illuminate\Mail\Mailables\Content;
use Illuminate\Mail\Mailables\Envelope;
use Illuminate\Queue\SerializesModels;

/** Owner notice for the same event. Always English (Owner area). Names the website, never the customer's contact data. */
class ScheduledBackupExhaustedOwner extends Mailable implements ShouldQueue
{
    use Queueable, SerializesModels;

    public function __construct(public readonly Website $website, public readonly string $period, public readonly int $attempts)
    {
        $this->locale('en');
        $this->afterCommit();
    }

    public function envelope(): Envelope
    {
        return new Envelope(subject: __('emails.backup_exhausted_owner.subject', [], 'en'));
    }

    public function content(): Content
    {
        return new Content(markdown: 'mail.backup_exhausted_owner', with: [
            'host' => $this->website->host(),
            'uuid' => $this->website->uuid,
            'period' => $this->period,
            'attempts' => $this->attempts,
            'url' => route('owner.websites.show', $this->website),
        ]);
    }
}
