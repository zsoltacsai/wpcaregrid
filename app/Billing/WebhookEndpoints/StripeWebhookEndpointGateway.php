<?php

namespace App\Billing\WebhookEndpoints;

/** The only Stripe operations of stripe:webhook-endpoint: list endpoints, change one endpoint's enabled events. Nothing is created or deleted and the signing secret is untouched. */
interface StripeWebhookEndpointGateway
{
    /**
     * @return list<RemoteWebhookEndpoint>
     *
     * @throws WebhookEndpointException
     */
    public function endpoints(): array;

    /**
     * @param  list<string>  $events
     *
     * @throws WebhookEndpointException
     */
    public function setEnabledEvents(string $endpointId, array $events): RemoteWebhookEndpoint;
}
