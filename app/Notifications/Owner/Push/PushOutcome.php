<?php

namespace App\Notifications\Owner\Push;

enum PushOutcome: string
{
    case Sent = 'sent';
    /** 404/410: the push service says the subscription no longer exists. */
    case Gone = 'gone';
    case Failed = 'failed';
}
