<?php

namespace App\Billing\WebhookEndpoints;

use App\Billing\StripeClientFactory;
use Stripe\Exception\ApiConnectionException;
use Stripe\Exception\ApiErrorException;
use Stripe\Exception\AuthenticationException;
use Stripe\Exception\InvalidRequestException;
use Stripe\Exception\PermissionException;
use Stripe\Exception\RateLimitException;
use Stripe\StripeClient;
use Stripe\WebhookEndpoint;

/** Stripe API implementation. Needs a key with Webhook Endpoints read (list) and write (update). */
final class StripeApiWebhookEndpointGateway implements StripeWebhookEndpointGateway
{
    private const MAX_PAGES = 20;

    private ?StripeClient $client;

    public function __construct(private readonly string $secret, ?StripeClient $client = null)
    {
        $this->client = $client;
    }

    public function endpoints(): array
    {
        $result = [];

        try {
            $params = ['limit' => 100];
            for ($page = 0; $page < self::MAX_PAGES; $page++) {
                $list = $this->client()->webhookEndpoints->all($params);
                foreach ($list->data as $endpoint) {
                    $result[] = $this->map($endpoint);
                    $params['starting_after'] = $endpoint->id;
                }
                if (! $list->has_more) {
                    return $result;
                }
            }
        } catch (ApiErrorException $e) {
            throw new WebhookEndpointException($this->code($e));
        } catch (\Throwable) {
            // Never pass raw text on: it could quote request details.
            throw new WebhookEndpointException('unexpected_response');
        }

        throw new WebhookEndpointException('too_many_endpoints');
    }

    public function setEnabledEvents(string $endpointId, array $events): RemoteWebhookEndpoint
    {
        try {
            return $this->map($this->client()->webhookEndpoints->update($endpointId, ['enabled_events' => array_values($events)]));
        } catch (ApiErrorException $e) {
            throw new WebhookEndpointException($this->code($e));
        } catch (\Throwable) {
            throw new WebhookEndpointException('unexpected_response');
        }
    }

    private function map(WebhookEndpoint $endpoint): RemoteWebhookEndpoint
    {
        return new RemoteWebhookEndpoint(
            id: (string) $endpoint->id,
            url: (string) ($endpoint->url ?? ''),
            status: (string) ($endpoint->status ?? 'unknown'),
            apiVersion: isset($endpoint->api_version) ? (string) $endpoint->api_version : null,
            livemode: (bool) ($endpoint->livemode ?? false),
            enabledEvents: array_values(array_map('strval', (array) ($endpoint->enabled_events ?? []))),
        );
    }

    private function code(ApiErrorException $e): string
    {
        return match (true) {
            $e instanceof AuthenticationException => 'authentication',
            $e instanceof PermissionException => 'permission',
            $e instanceof RateLimitException => 'rate_limited',
            $e instanceof InvalidRequestException => 'invalid_request',
            $e instanceof ApiConnectionException => 'api_connection',
            default => 'api_error',
        };
    }

    private function client(): StripeClient
    {
        return $this->client ??= StripeClientFactory::make($this->secret);
    }
}
