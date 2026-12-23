<?php

namespace Tests\Feature;

use App\Billing\InvoicePaymentReader;
use App\Invoicing\InvoiceIntentWorkflow;
use App\Models\AdminAuditEvent;
use App\Models\BillingInvoice;
use App\Models\BillingReconciliationMarker as Marker;
use App\Models\Customer;
use App\Models\InvoiceIntent;
use App\Models\RecoveryOffer;
use App\Models\Subscription;
use App\Models\Website;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Queue;
use Illuminate\Support\Str;
use RuntimeException;
use Tests\Concerns\SendsStripeWebhooks;
use Tests\TestCase;

/** On live data the invoice does not name its payment intent; the link is found from Stripe afterwards. */
class LinkReconciliationMarkersTest extends TestCase
{
    use RefreshDatabase, SendsStripeWebhooks;

    private const T0 = 1_800_000_000;

    /** @var array<string, list<string>|RuntimeException> */
    public array $paid = [];

    /** @var list<string> */
    public array $asked = [];

    protected function setUp(): void
    {
        parent::setUp();
        Queue::fake();
        $this->useWebhookSecret();
        $this->app->instance(InvoicePaymentReader::class, new class($this) implements InvoicePaymentReader
        {
            public function __construct(private readonly LinkReconciliationMarkersTest $test) {}

            public function invoicesPaidBy(string $paymentIntentId): array
            {
                $this->test->asked[] = $paymentIntentId;
                $answer = $this->test->paid[$paymentIntentId] ?? [];

                return $answer instanceof RuntimeException ? throw $answer : $answer;
            }
        });
    }

    /** @return array{customer: Customer, subscription: Subscription, invoice: BillingInvoice} */
    private function paidCustomer(string $suffix): array
    {
        $customer = Customer::factory()->withUser()->create(['stripe_customer_id' => 'cus_'.$suffix]);
        $subscription = Subscription::factory()->for($customer)->create(['stripe_customer_id' => 'cus_'.$suffix, 'stripe_subscription_id' => 'sub_'.$suffix]);
        $invoice = BillingInvoice::create([
            'stripe_invoice_id' => 'in_'.$suffix, 'stripe_customer_id' => 'cus_'.$suffix, 'stripe_subscription_id' => 'sub_'.$suffix,
            'subscription_id' => $subscription->id, 'customer_id' => $customer->id,
            'subtotal' => 1899000, 'discount_total' => 0, 'tax_total' => 0, 'total' => 1899000,
            'amount_paid' => 1899000, 'amount_due' => 0, 'currency' => 'HUF',
            'invoice_status' => 'paid', 'stripe_created_at' => now(), 'paid_at' => now(),
        ]);

        return compact('customer', 'subscription', 'invoice');
    }

    private function disputed(string $suffix): Marker
    {
        $this->stripeEvent('charge.dispute.created', [
            'id' => 'dp_'.$suffix, 'object' => 'dispute', 'amount' => 1899000, 'currency' => 'huf',
            'charge' => 'ch_'.$suffix, 'payment_intent' => 'pi_'.$suffix, 'reason' => 'fraudulent', 'status' => 'needs_response',
        ], 'evt_dp_'.$suffix, self::T0)->assertStatus(204);

        return Marker::where('stripe_object_id', 'dp_'.$suffix)->sole();
    }

    private function refunded(string $suffix, string $customer): Marker
    {
        $this->stripeEvent('charge.refunded', [
            'id' => 'ch_'.$suffix, 'object' => 'charge', 'amount' => 1899000, 'amount_refunded' => 1899000,
            'currency' => 'huf', 'customer' => $customer, 'payment_intent' => 'pi_'.$suffix, 'refunded' => true,
        ], 'evt_re_'.$suffix, self::T0)->assertStatus(204);

        return Marker::where('stripe_object_id', 'ch_'.$suffix)->sole();
    }

    public function test_a_dispute_gets_its_customer_and_invoice_from_the_payment(): void
    {
        $paid = $this->paidCustomer('a');
        $marker = $this->disputed('a');
        $this->assertNull($marker->customer_id);
        $this->assertSame([], $this->asked, 'The webhook itself never waits for Stripe.');
        $this->paid['pi_a'] = ['in_a'];

        $this->artisan('stripe:markers:link')->expectsOutput('Checked: 1, linked: 1, failed: 0')->assertSuccessful();

        $marker->refresh();
        $this->assertSame($paid['customer']->id, $marker->customer_id);
        $this->assertSame($paid['subscription']->id, $marker->subscription_id);
        $this->assertSame($paid['invoice']->id, $marker->billing_invoice_id);
        $this->assertSame('open', $marker->status);
        $this->assertSame('pi_a', $paid['invoice']->fresh()->stripe_payment_intent_id);
        $this->assertSame(1, AdminAuditEvent::where('event', 'billing_marker.linked')->count());

        $this->artisan('stripe:markers:link')->expectsOutput('Checked: 0, linked: 0, failed: 0')->assertSuccessful();
    }

    public function test_a_refund_also_puts_the_invoice_intent_under_review(): void
    {
        $paid = $this->paidCustomer('r');
        $intent = app(InvoiceIntentWorkflow::class)->recordPaidInvoice($paid['invoice'], 'evt_paid_r');
        $marker = $this->refunded('r', 'cus_r');
        $this->assertSame($paid['customer']->id, $marker->customer_id);
        $this->assertNull($marker->billing_invoice_id);
        $this->assertNull($intent->fresh()->refund_review_required_at);
        $this->paid['pi_r'] = ['in_r'];

        $this->artisan('stripe:markers:link')->assertSuccessful();

        $this->assertSame($paid['invoice']->id, $marker->fresh()->billing_invoice_id);
        $this->assertSame('refund_review_required', $intent->fresh()->blocked_reason);
        $this->assertSame(1, InvoiceIntent::count());
    }

    public function test_nothing_is_guessed(): void
    {
        $this->paidCustomer('x');
        $this->paidCustomer('y');
        $two = $this->disputed('two');
        $unknown = $this->disputed('unknown');
        $none = $this->disputed('none');
        $conflict = $this->refunded('conflict', 'cus_x');
        $this->paid = ['pi_two' => ['in_x', 'in_y'], 'pi_unknown' => ['in_elsewhere'], 'pi_conflict' => ['in_y']];

        $this->artisan('stripe:markers:link')->expectsOutput('Checked: 4, linked: 0, failed: 0')->assertSuccessful();

        foreach ([$two, $unknown, $none] as $marker) {
            $this->assertNull($marker->fresh()->customer_id);
        }
        $this->assertSame($conflict->customer_id, $conflict->fresh()->customer_id);
        $this->assertNull($conflict->fresh()->billing_invoice_id);
        $this->assertSame(0, BillingInvoice::whereNotNull('stripe_payment_intent_id')->count());
    }

    public function test_a_stripe_error_stops_neither_the_others_nor_the_next_try(): void
    {
        $this->paidCustomer('ok');
        $this->paidCustomer('err');
        $ok = $this->disputed('ok');
        $err = $this->disputed('err');
        $this->paid = ['pi_ok' => ['in_ok'], 'pi_err' => new RuntimeException('down')];

        $this->artisan('stripe:markers:link')->expectsOutput('Checked: 2, linked: 1, failed: 1')->assertFailed();
        $this->assertNotNull($ok->fresh()->billing_invoice_id);
        $this->assertNull($err->fresh()->billing_invoice_id);

        $this->paid['pi_err'] = ['in_err'];
        $this->artisan('stripe:markers:link')->expectsOutput('Checked: 1, linked: 1, failed: 0')->assertSuccessful();
    }

    public function test_it_gives_up_after_seven_days(): void
    {
        $this->disputed('old');
        $this->travel(8)->days();

        $this->artisan('stripe:markers:link')->expectsOutput('Checked: 0, linked: 0, failed: 0')->assertSuccessful();
        $this->assertSame([], $this->asked);
    }

    public function test_a_later_invoice_event_does_not_erase_the_payment(): void
    {
        $paid = $this->paidCustomer('k');
        $paid['invoice']->update(['stripe_payment_intent_id' => 'pi_k', 'last_stripe_event_at' => now()->subYear()]);

        $this->stripeEvent('invoice.paid', [
            'id' => 'in_k', 'object' => 'invoice', 'customer' => 'cus_k', 'status' => 'paid', 'currency' => 'huf',
            'subtotal' => 1899000, 'total' => 1899000, 'amount_paid' => 1899000, 'amount_due' => 0, 'created' => self::T0,
            'parent' => ['subscription_details' => ['subscription' => 'sub_k', 'metadata' => []]],
        ], 'evt_in_k', self::T0)->assertStatus(204);

        $this->assertSame('evt_in_k', $paid['invoice']->fresh()->last_stripe_event_id);
        $this->assertSame('pi_k', $paid['invoice']->fresh()->stripe_payment_intent_id);
    }

    public function test_a_disputed_recovery_offer_is_linked_to_its_customer_and_never_looked_up(): void
    {
        $offer = $this->paidOffer('pi_offer');

        $marker = $this->disputed('offer');

        $this->assertSame($offer->customer_id, $marker->customer_id);
        $this->artisan('stripe:markers:link')->expectsOutput('Checked: 0, linked: 0, failed: 0')->assertSuccessful();
        $this->assertSame([], $this->asked);
    }

    public function test_an_offer_paid_after_its_dispute_event_still_gives_the_customer(): void
    {
        $marker = $this->disputed('late');
        $this->assertNull($marker->customer_id);
        $offer = $this->paidOffer('pi_late');

        $this->artisan('stripe:markers:link')->expectsOutput('Checked: 1, linked: 1, failed: 0')->assertSuccessful();
        $this->assertSame($offer->customer_id, $marker->fresh()->customer_id);
        $this->assertSame([], $this->asked);
    }

    public function test_an_invoice_that_arrives_later_is_linked_by_a_later_run(): void
    {
        $marker = $this->refunded('early', 'cus_early');
        $this->paid['pi_early'] = ['in_early'];
        $this->artisan('stripe:markers:link')->expectsOutput('Checked: 1, linked: 0, failed: 0')->assertSuccessful();

        $paid = $this->paidCustomer('early');
        $paid['invoice']->update(['customer_id' => null, 'subscription_id' => null]);
        $this->artisan('stripe:markers:link')->expectsOutput('Checked: 1, linked: 0, failed: 0')->assertSuccessful();

        $paid['invoice']->update(['customer_id' => $paid['customer']->id, 'subscription_id' => $paid['subscription']->id]);
        $this->artisan('stripe:markers:link')->expectsOutput('Checked: 1, linked: 1, failed: 0')->assertSuccessful();
        $this->assertSame($paid['invoice']->id, $marker->fresh()->billing_invoice_id);

        // The paid event comes last: its intent starts under review.
        $intent = app(InvoiceIntentWorkflow::class)->recordPaidInvoice($paid['invoice']->fresh(), 'evt_paid_early');
        $this->assertSame('refund_review_required', $intent->fresh()->blocked_reason);
    }

    public function test_an_invoice_paid_by_two_payments_is_reviewed_and_keeps_the_first(): void
    {
        $paid = $this->paidCustomer('multi');
        $paid['invoice']->update(['stripe_payment_intent_id' => 'pi_first']);
        $intent = app(InvoiceIntentWorkflow::class)->recordPaidInvoice($paid['invoice'], 'evt_paid_multi');
        $marker = $this->refunded('second', 'cus_multi');
        $this->paid['pi_second'] = ['in_multi'];

        $this->artisan('stripe:markers:link')->assertSuccessful();

        $this->assertSame($paid['invoice']->id, $marker->fresh()->billing_invoice_id);
        $this->assertSame('pi_first', $paid['invoice']->fresh()->stripe_payment_intent_id);
        $this->assertSame('refund_review_required', $intent->fresh()->blocked_reason);
    }

    private function paidOffer(string $paymentIntentId): RecoveryOffer
    {
        $customer = Customer::factory()->withUser()->create();
        $offer = (new RecoveryOffer)->forceFill([
            'uuid' => (string) Str::uuid(), 'customer_id' => $customer->id, 'website_id' => Website::factory()->for($customer)->create()->id,
            'title' => 'Cleanup', 'scope' => 'Cleanup', 'amount' => 1899000, 'currency' => 'HUF',
            'valid_until' => now()->addDay(), 'status' => 'paid', 'stripe_payment_intent_id' => $paymentIntentId,
        ]);
        $offer->save();

        return $offer;
    }
}
