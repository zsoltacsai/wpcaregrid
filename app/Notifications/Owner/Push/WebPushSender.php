<?php

namespace App\Notifications\Owner\Push;

use App\Models\OwnerPushSubscription;

interface WebPushSender
{
    public function send(OwnerPushSubscription $subscription, PushMessage $message): PushOutcome;
}
