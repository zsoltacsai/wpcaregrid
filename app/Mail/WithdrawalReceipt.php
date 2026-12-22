<?php

namespace App\Mail;

use App\Models\WithdrawalStatement;
use Illuminate\Bus\Queueable;
use Illuminate\Contracts\Queue\ShouldQueue;
use Illuminate\Database\Eloquent\Collection;
use Illuminate\Mail\Mailable;
use Illuminate\Mail\Mailables\Content;
use Illuminate\Mail\Mailables\Envelope;
use Illuminate\Queue\SerializesModels;

/** The consumer's receipt on a durable medium: the content of the statement and the time it arrived. */
class WithdrawalReceipt extends Mailable implements ShouldQueue
{
    use Queueable, SerializesModels;

    /** @param Collection<int, WithdrawalStatement> $statements */
    public function __construct(public readonly Collection $statements)
    {
        $this->locale($this->statements->first()->locale);
    }

    public function envelope(): Envelope
    {
        return new Envelope(subject: __('emails.withdrawal_receipt.subject'));
    }

    public function content(): Content
    {
        return new Content(markdown: 'mail.withdrawal', with: ['texts' => 'emails.withdrawal_receipt', 'statements' => $this->statements]);
    }
}
