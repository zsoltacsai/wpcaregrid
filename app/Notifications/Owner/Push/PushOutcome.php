<?php

namespace App\Notifications\Owner\Push;

enum PushOutcome: string
{
    case Sent = 'sent';
    /** 404/410: the push service says the subscription no longer exists. */
    case Gone = 'gone';
    /** Our side or transient (network, VAPID key, 5xx, 401/403/429): never counts against the device. */
    case Failed = 'failed';
    /** The push service refused this subscription itself (other 4xx, invalid keys): counts toward removal. */
    case Rejected = 'rejected';
}
