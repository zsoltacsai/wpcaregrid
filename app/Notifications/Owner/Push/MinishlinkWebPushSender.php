<?php

namespace App\Notifications\Owner\Push;

use App\Models\OwnerPushSubscription;
use GuzzleHttp\Client as GuzzleClient;
use Minishlink\WebPush\Subscription;
use Minishlink\WebPush\WebPush;
use Psr\Http\Client\ClientInterface;

/** Web Push over minishlink/web-push (VAPID, RFC 8030/8291/8292). Credentials come from config/webpush.php only. */
final class MinishlinkWebPushSender implements WebPushSender
{
    /** Redirects are never followed: the endpoint host is allow-listed, a redirect target is not. */
    public const HTTP_OPTIONS = ['timeout' => 10, 'connect_timeout' => 5, 'allow_redirects' => false, 'http_errors' => false];

    public function __construct(private readonly ?ClientInterface $client = null) {}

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
            ]], [], $this->client ?? new GuzzleClient(self::HTTP_OPTIONS));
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

        $status = $report->getResponse()?->getStatusCode();
        // The library counts anything below 400 as success; a 3xx (an unfollowed redirect) is not a delivery.
        if ($report->isSuccess() && $status !== null && $status >= 200 && $status < 300) {
            return PushOutcome::Sent;
        }

        if ($report->isSubscriptionExpired()) {
            return PushOutcome::Gone;
        }

        // 401/403 (VAPID/auth) and 429 are our side or transient; other 4xx mean this subscription is unusable.
        return $status !== null && $status >= 400 && $status < 500 && ! in_array($status, [401, 403, 429], true)
            ? PushOutcome::Rejected
            : PushOutcome::Failed;
    }
}
