<?php

namespace App\Billing\WebhookEndpoints;

/** What the command may know about a Stripe webhook endpoint. The signing secret is never read. */
final class RemoteWebhookEndpoint
{
    /** @param list<string> $enabledEvents */
    public function __construct(
        public readonly string $id,
        public readonly string $url,
        public readonly string $status,
        public readonly ?string $apiVersion,
        public readonly bool $livemode,
        public readonly array $enabledEvents,
    ) {}
}
