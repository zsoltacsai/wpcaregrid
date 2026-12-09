<?php

namespace Tests\Fakes;

use App\Billing\WebhookEndpoints\RemoteWebhookEndpoint;
use App\Billing\WebhookEndpoints\StripeWebhookEndpointGateway;
use App\Billing\WebhookEndpoints\WebhookEndpointException;

final class FakeWebhookEndpointGateway implements StripeWebhookEndpointGateway
{
    /** @var list<RemoteWebhookEndpoint> */
    public array $remote = [];

    public int $updates = 0;

    public ?string $failWith = null;

    public ?string $failOnUpdateWith = null;

    public function endpoints(): array
    {
        if ($this->failWith) {
            throw new WebhookEndpointException($this->failWith);
        }

        return $this->remote;
    }

    public function setEnabledEvents(string $endpointId, array $events): RemoteWebhookEndpoint
    {
        $this->updates++;
        if ($this->failOnUpdateWith) {
            throw new WebhookEndpointException($this->failOnUpdateWith);
        }
        foreach ($this->remote as $i => $e) {
            if ($e->id === $endpointId) {
                return $this->remote[$i] = new RemoteWebhookEndpoint($e->id, $e->url, $e->status, $e->apiVersion, $e->livemode, $events);
            }
        }
        throw new WebhookEndpointException('invalid_request');
    }
}
