<?php

namespace App\Notifications\Owner;

use App\Models\OwnerPushSubscription;
use App\Models\User;
use App\Notifications\Owner\Push\PushMessage;
use App\Notifications\Owner\Push\PushOutcome;
use App\Notifications\Owner\Push\WebPushSender;

/** Sends one push to every device of one Owner login and keeps the subscription list clean. */
final class OwnerPushService
{
    public function __construct(private readonly WebPushSender $sender) {}

    /**
     * @return array{sent: int, gone: int, failed: int} per device
     */
    public function sendToUser(User $user, PushMessage $message): array
    {
        $counts = ['sent' => 0, 'gone' => 0, 'failed' => 0];
        if (! config('webpush.enabled')) {
            return $counts;
        }

        $limit = max(1, (int) config('webpush.failures_before_removal', 5));
        OwnerPushSubscription::query()->where('user_id', $user->id)->orderBy('id')->get()->each(
            function (OwnerPushSubscription $subscription) use ($message, &$counts, $limit): void {
                $outcome = $this->sender->send($subscription, $message);
                $counts[$outcome->value]++;

                match ($outcome) {
                    PushOutcome::Sent => $subscription->forceFill(['last_success_at' => now(), 'failure_count' => 0])->save(),
                    // The push service said the endpoint is gone: remove it, nothing to retry.
                    PushOutcome::Gone => $subscription->delete(),
                    PushOutcome::Failed => $subscription->forceFill([
                        'last_failure_at' => now(), 'failure_count' => $subscription->failure_count + 1,
                    ])->save(),
                };
                if ($outcome === PushOutcome::Failed && $subscription->failure_count >= $limit) {
                    $subscription->delete();
                }
            },
        );

        return $counts;
    }
}
