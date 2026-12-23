<?php

namespace Tests\Unit;

use App\Billing\StripeApiInvoicePaymentReader;
use PHPUnit\Framework\Attributes\TestWith;
use RuntimeException;
use Stripe\ApiRequestor;
use Stripe\HttpClient\ClientInterface;
use Stripe\HttpClient\CurlClient;
use Tests\TestCase;

class StripeApiInvoicePaymentReaderTest extends TestCase
{
    protected function tearDown(): void
    {
        ApiRequestor::setHttpClient(new CurlClient);
        parent::tearDown();
    }

    /** @param  list<string>  $invoices */
    private function stripe(array $invoices): object
    {
        $http = new class($invoices) implements ClientInterface
        {
            /** @var list<array{0: string, 1: string, 2: array<string, mixed>}> */
            public array $requests = [];

            /** @param  list<string>  $invoices */
            public function __construct(private readonly array $invoices) {}

            public function request($method, $absUrl, $headers, $params, $hasFile, $apiMode = 'v1', $maxNetworkRetries = null)
            {
                $this->requests[] = [strtoupper($method), $absUrl, $params];

                return [json_encode(['object' => 'list', 'has_more' => false, 'data' => array_map(
                    fn (string $id) => ['id' => 'inpay_'.$id, 'object' => 'invoice_payment', 'invoice' => $id, 'status' => 'paid'],
                    $this->invoices,
                )], JSON_THROW_ON_ERROR), 200, []];
            }
        };
        ApiRequestor::setHttpClient($http);

        return $http;
    }

    public function test_it_reads_the_invoice_of_a_payment(): void
    {
        $http = $this->stripe(['in_1', 'in_1']);

        $this->assertSame(['in_1'], (new StripeApiInvoicePaymentReader('sk_test_x'))->invoicesPaidBy('pi_1'));
        $this->assertCount(1, $http->requests);
        [$method, $url, $params] = $http->requests[0];
        $this->assertSame('GET', $method);
        $this->assertStringEndsWith('/v1/invoice_payments', $url);
        $this->assertSame(['type' => 'payment_intent', 'payment_intent' => 'pi_1'], $params['payment']);
        $this->assertSame('paid', $params['status']);
    }

    public function test_several_invoices_stay_several(): void
    {
        $this->stripe(['in_1', 'in_2', 'in_3']);

        $this->assertCount(2, (new StripeApiInvoicePaymentReader('sk_test_x'))->invoicesPaidBy('pi_1'));
    }

    #[TestWith([null, false, 'pi_1'])]
    #[TestWith(['sk_live_x', false, 'pi_1'])]
    #[TestWith(['rk_other', true, 'pi_1'])]
    #[TestWith(['sk_test_x', false, '../customers'])]
    public function test_it_refuses_before_any_request(?string $secret, bool $live, string $payment): void
    {
        $http = $this->stripe([]);
        try {
            (new StripeApiInvoicePaymentReader($secret, $live))->invoicesPaidBy($payment);
            $this->fail('Expected a refusal.');
        } catch (RuntimeException) {
            $this->assertSame([], $http->requests);
        }
    }
}
