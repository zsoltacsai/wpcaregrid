<?php

namespace Tests\Unit;

use App\Billing\StripeClientFactory;
use App\Billing\WebhookEndpoints\StripeApiWebhookEndpointGateway;
use App\Billing\WebhookEndpoints\WebhookEndpointException;
use PHPUnit\Framework\Attributes\DataProvider;
use Stripe\ApiRequestor;
use Stripe\HttpClient\ClientInterface;
use Stripe\HttpClient\CurlClient;
use Tests\TestCase;

/** The real gateway against a scripted HTTP layer returning stripe-php's real object shapes. */
class StripeApiWebhookEndpointGatewayTest extends TestCase
{
    private const SECRET = 'sk_'.'test_unitWebhookGatewaySecret';

    protected function tearDown(): void
    {
        ApiRequestor::setHttpClient(new CurlClient);
        parent::tearDown();
    }

    private function gateway(ScriptedWebhookHttp $http): StripeApiWebhookEndpointGateway
    {
        ApiRequestor::setHttpClient($http);

        return new StripeApiWebhookEndpointGateway(self::SECRET, StripeClientFactory::make(self::SECRET));
    }

    private static function endpoint(string $id, array $events = ['invoice.paid', 'charge.refunded'], ?string $version = '2026-09-30.endive'): array
    {
        return ['id' => $id, 'object' => 'webhook_endpoint', 'url' => "https://{$id}.example.test/stripe/webhook", 'status' => 'enabled',
            'api_version' => $version, 'livemode' => false, 'enabled_events' => $events, 'secret' => 'whsec_mustNeverBeRead'];
    }

    private static function list(array $data, bool $more = false): array
    {
        return [200, ['object' => 'list', 'data' => $data, 'has_more' => $more, 'url' => '/v1/webhook_endpoints']];
    }

    public function test_maps_endpoints_page_by_page(): void
    {
        $http = new ScriptedWebhookHttp([
            self::list([self::endpoint('we_1'), self::endpoint('we_2', ['*'], null)], true),
            self::list([self::endpoint('we_3')]),
        ]);

        $endpoints = $this->gateway($http)->endpoints();

        $this->assertSame(['we_1', 'we_2', 'we_3'], array_map(fn ($e) => $e->id, $endpoints));
        $this->assertSame(['invoice.paid', 'charge.refunded'], $endpoints[0]->enabledEvents);
        $this->assertSame(['*'], $endpoints[1]->enabledEvents);
        $this->assertNull($endpoints[1]->apiVersion);
        $this->assertSame('enabled', $endpoints[0]->status);
        $this->assertFalse($endpoints[0]->livemode);
        $this->assertSame(['GET', 'GET'], array_column($http->requests, 'method'));
        $this->assertStringContainsString('/v1/webhook_endpoints', $http->requests[0]['url']);
        $this->assertSame(100, (int) $http->requests[0]['params']['limit']);
        $this->assertSame('we_2', $http->requests[1]['params']['starting_after']);
    }

    public function test_an_endless_listing_is_bounded(): void
    {
        $http = new ScriptedWebhookHttp(array_fill(0, 25, self::list([self::endpoint('we_1')], true)));

        try {
            $this->gateway($http)->endpoints();
            $this->fail('expected an exception');
        } catch (WebhookEndpointException $e) {
            $this->assertSame('too_many_endpoints', $e->reason);
            $this->assertCount(20, $http->requests);
        }
    }

    public function test_update_sends_only_enabled_events(): void
    {
        $http = new ScriptedWebhookHttp([[200, self::endpoint('we_1', ['invoice.paid'])]]);

        $updated = $this->gateway($http)->setEnabledEvents('we_1', ['invoice.paid']);

        $this->assertSame(['invoice.paid'], $updated->enabledEvents);
        $this->assertSame('POST', $http->requests[0]['method']);
        $this->assertStringEndsWith('/v1/webhook_endpoints/we_1', $http->requests[0]['url']);
        $this->assertSame(['enabled_events' => ['invoice.paid']], $http->requests[0]['params']);
    }

    #[DataProvider('failures')]
    public function test_stripe_errors_become_fixed_codes_without_the_message(int $status, string $type, string $code): void
    {
        $http = new ScriptedWebhookHttp([[$status, ['error' => ['type' => $type, 'message' => 'Invalid key '.self::SECRET]]]]);

        try {
            $this->gateway($http)->endpoints();
            $this->fail('expected an exception');
        } catch (WebhookEndpointException $e) {
            $this->assertSame($code, $e->reason);
            $this->assertStringNotContainsString('unitWebhookGatewaySecret', $e->getMessage());
        }
    }

    public static function failures(): array
    {
        return [
            'authentication' => [401, 'authentication_error', 'authentication'],
            'permission' => [403, 'invalid_request_error', 'permission'],
            'rate limit' => [429, 'rate_limit_error', 'rate_limited'],
            'invalid request' => [400, 'invalid_request_error', 'invalid_request'],
            'server' => [500, 'api_error', 'api_error'],
        ];
    }

    public function test_an_unexpected_failure_does_not_leak_raw_text(): void
    {
        $http = new ScriptedWebhookHttp([]);

        try {
            $this->gateway($http)->endpoints();
            $this->fail('expected an exception');
        } catch (WebhookEndpointException $e) {
            $this->assertSame('unexpected_response', $e->reason);
        }
    }
}

final class ScriptedWebhookHttp implements ClientInterface
{
    /** @var list<array{method: string, url: string, params: array<string, mixed>}> */
    public array $requests = [];

    /** @param list<array{0: int, 1: array<string, mixed>}> $responses */
    public function __construct(private array $responses) {}

    public function request($method, $absUrl, $headers, $params, $hasFile, $apiMode = 'v1', $maxNetworkRetries = null)
    {
        $this->requests[] = ['method' => strtoupper((string) $method), 'url' => (string) $absUrl, 'params' => (array) $params];
        $response = array_shift($this->responses);
        if (! is_array($response)) {
            throw new \RuntimeException('Unexpected Stripe API request with '.self::class);
        }

        return [json_encode($response[1], JSON_THROW_ON_ERROR), $response[0], ['Request-Id' => 'req_test']];
    }
}
