<?php

namespace Tests\Feature;

use App\Billing\RevenueWatch;
use App\Models\BillingInvoice;
use App\Models\BillingReconciliationMarker;
use App\Models\Customer;
use App\Models\CustomerBillingIdentity;
use App\Models\StripeWebhookInbox;
use App\Models\Subscription;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Tests\TestCase;

class RevenueWatchTest extends TestCase
{
    use RefreshDatabase;

    private function invoice(string $suffix, string $country, string $type, string $currency = 'HUF', int $amount = 1000000, string $date = '2026-06-01 12:00:00', bool $live = true): BillingInvoice
    {
        $customer = Customer::factory()->withUser()->create(['stripe_customer_id' => 'cus_'.$suffix]);
        $subscription = Subscription::factory()->for($customer)->create(['stripe_customer_id' => 'cus_'.$suffix]);
        $identity = CustomerBillingIdentity::forceCreate(['customer_id' => $customer->id, 'version' => 1, 'source' => 'checkout_webhook', 'customer_type' => $type, 'legal_name' => 'Buyer', 'country_code' => $country, 'declared_business_status' => $type === 'company', 'verification_status' => 'not_required']);
        $invoice = BillingInvoice::create(['stripe_invoice_id' => 'in_'.$suffix, 'subscription_id' => $subscription->id, 'customer_id' => $customer->id, 'billing_identity_id' => $identity->id, 'amount_paid' => $amount, 'tax_total' => 0, 'currency' => $currency, 'invoice_status' => 'paid', 'paid_at' => $date]);
        $invoice->forceFill(['billing_identity_id' => $identity->id])->save();
        StripeWebhookInbox::create(['stripe_event_id' => 'evt_'.$suffix, 'type' => 'invoice.paid', 'object_id' => $invoice->stripe_invoice_id, 'livemode' => $live, 'payload' => '{}', 'status' => 'processed']);

        return $invoice;
    }

    public function test_groups_purchase_identity_excludes_test_payments_and_keeps_currencies_separate(): void
    {
        $this->invoice('hu', 'HU', 'company');
        $this->invoice('de', 'DE', 'individual', 'EUR', 1000);
        $this->invoice('test', 'HU', 'individual', 'HUF', 999, live: false);
        $rows = app(RevenueWatch::class)->year(2026);
        $this->assertCount(2, $rows);
        $this->assertSame(['DE', 'HU'], collect($rows)->pluck('country')->sort()->values()->all());
        $this->assertTrue(collect($rows)->contains(fn ($row) => $row['currency'] === 'EUR'));
        $this->assertTrue(app(RevenueWatch::class)->indicators(2026)['eu_private']['incomplete']);
        $invoice = BillingInvoice::where('stripe_invoice_id', 'in_hu')->firstOrFail();
        CustomerBillingIdentity::forceCreate(['customer_id' => $invoice->customer_id, 'version' => 2, 'source' => 'profile', 'customer_type' => 'individual', 'legal_name' => 'Changed profile', 'country_code' => 'DE', 'declared_business_status' => false, 'verification_status' => 'not_required']);
        $this->assertSame('HU', collect(app(RevenueWatch::class)->year(2026))->firstWhere('currency', 'HUF')['country']);
    }

    public function test_year_boundary_uses_budapest_calendar(): void
    {
        $this->invoice('dec', 'HU', 'individual', 'HUF', 500, '2026-12-31 22:30:00');
        $this->invoice('jan', 'HU', 'individual', 'HUF', 700, '2026-12-31 23:30:00');
        $rows = app(RevenueWatch::class)->year(2026);
        $this->assertSame(500, $rows[0]['net']);
        $this->assertSame(700, app(RevenueWatch::class)->year(2027)[0]['net']);
    }

    public function test_missing_aam_limit_is_reported_without_extrapolation(): void
    {
        $this->invoice('none', 'HU', 'individual');
        $this->assertSame('not_configured', app(RevenueWatch::class)->indicators(2029)['aam']['level']);
    }

    public function test_unknown_identity_and_known_refund_are_reported_without_guessing(): void
    {
        $invoice = $this->invoice('refund', 'HU', 'individual', 'HUF', 1000000);
        $invoice->forceFill(['billing_identity_id' => null])->save();
        BillingReconciliationMarker::forceCreate(['kind' => 'refund', 'stripe_object_id' => 'ch_refund', 'stripe_charge_id' => 'ch_refund', 'stripe_payment_intent_id' => null, 'stripe_event_id' => 'evt_refund', 'last_stripe_event_id' => 'evt_refund', 'billing_invoice_id' => $invoice->id, 'customer_id' => $invoice->customer_id, 'currency' => 'HUF', 'amount' => 250000, 'charge_amount' => 1000000, 'status' => 'open']);
        $row = app(RevenueWatch::class)->year(2026)[0];
        $this->assertSame('unknown', $row['country']);
        $this->assertSame('unknown', $row['buyer_type']);
        $this->assertSame(250000, $row['refunds']);
        $this->assertSame(750000, $row['net']);
        $this->assertSame(1, $row['refund_invoice_count']);
    }

    public function test_levels_cover_all_thresholds(): void
    {
        config(['revenue_watch.aam_limits' => [2026 => 1000000, 2027 => 1000000, 2028 => 1000000, 2029 => 1000000]]);
        foreach ([['60', 600000], ['80', 800000], ['95', 950000], ['over', 1000001]] as $index => [$expected, $amount]) {
            $year = 2026 + $index;
            $invoice = $this->invoice('level'.$expected, 'HU', 'company', 'HUF', (int) $amount);
            $invoice->forceFill(['paid_at' => "$year-06-01 12:00:00"])->save();
            $this->assertSame($expected, app(RevenueWatch::class)->indicators($year)['aam']['level']);
        }
    }
}
