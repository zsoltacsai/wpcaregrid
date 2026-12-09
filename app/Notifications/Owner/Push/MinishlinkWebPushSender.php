<?php

namespace App\Notifications\Owner\Push;

use App\Models\OwnerPushSubscription;
use GuzzleHttp\Client as GuzzleClient;
use Minishlink\WebPush\Subscription;
use Minishlink\WebPush\WebPush;

/** Web Push over minishlink/web-push (VAPID, RFC 8030/8291/8292). Credentials come from config/webpush.php only. */
final class MinishlinkWebPushSender implements WebPushSender
{
    public function send(OwnerPushSubscription $subscription, PushMessage $message): PushOutcome
    {
        if (! config('webpush.enabled')) {
            return PushOutcome::Failed;
        }

        try {
            $client = new WebPush(['VAPID' => [
                'subject' => (string) config('webpush.vapid.subject'),
                'publicKey' => (string) config('webpush.vapid.public_key'),
                'privateKey' => (string) config('webpush.vapid.private_key'),
            ]], [], new GuzzleClient(['timeout' => 10, 'connect_timeout' => 5, 'allow_redirects' => false, 'http_errors' => false]));
            $options = ['TTL' => (int) config('webpush.ttl_seconds', 3600), 'urgency' => 'high'];
            if ($message->topic !== null) {
                $options['topic'] = $message->topic;
            }
            $report = $client->sendOneNotification(
                Subscription::create([
                    'endpoint' => $subscription->endpoint,
                    'publicKey' => $subscription->public_key,
                    'authToken' => $subscription->auth_token,
                    'contentEncoding' => 'aes128gcm',
                ]),
                $message->toJson(),
                $options,
            );
        } catch (\Throwable) {
            // The exception text may mention the endpoint or key material: it is not logged or returned.
            return PushOutcome::Failed;
        }

        if ($report->isSuccess()) {
            return PushOutcome::Sent;
        }

        return $report->isSubscriptionExpired() ? PushOutcome::Gone : PushOutcome::Failed;
    }
}
