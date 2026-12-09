<?php

namespace App\Billing\WebhookEndpoints;

use App\Checkout\StripeWebhookEvents;

/** The difference between an endpoint's enabled events and what the code needs. */
final class WebhookEndpointPlan
{
    /** @param list<string> $planned @param list<string> $missing @param list<string> $surplus */
    private function __construct(
        public readonly array $planned,
        public readonly array $missing,
        public readonly array $surplus,
    ) {}

    public static function for(RemoteWebhookEndpoint $endpoint): self
    {
        $current = array_values(array_unique($endpoint->enabledEvents));
        $required = StripeWebhookEvents::subscribed();
        // An optional handled event the Owner already subscribed to stays; it is not surplus.
        $kept = array_values(array_intersect(StripeWebhookEvents::optional(), $current));
        $planned = [...$required, ...$kept];

        return new self(
            $planned,
            array_values(array_diff($required, $current)),
            array_values(array_diff($current, $planned)),
        );
    }

    public function inSync(): bool
    {
        return $this->missing === [] && $this->surplus === [];
    }
}
