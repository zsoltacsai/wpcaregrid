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

/** Owner notice of withdrawal or termination statements, all of one kind. Always English (Owner area). It carries the statement, because handling it has a deadline. */
class WithdrawalReceivedOwner extends Mailable implements ShouldQueue
{
    use Queueable, SerializesModels;

    /** @param Collection<int, WithdrawalStatement> $statements */
    public function __construct(public readonly Collection $statements)
    {
        $this->locale('en');
    }

    public function envelope(): Envelope
    {
        return new Envelope(subject: __('emails.'.$this->statements->first()->kind.'_received_owner.subject'));
    }

    public function content(): Content
    {
        return new Content(markdown: 'mail.withdrawal', with: ['texts' => 'emails.'.$this->statements->first()->kind.'_received_owner', 'statements' => $this->statements, 'forOwner' => true]);
    }
}
