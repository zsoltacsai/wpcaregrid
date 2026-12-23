<?php

namespace Tests\Feature;

use App\Billing\RevenueWatch;
use App\Connector\HealthStatus;
use App\Models\BillingInvoice;
use App\Models\BillingReconciliationMarker;
use App\Models\Customer;
use App\Models\CustomerBillingIdentity;
use App\Models\InvoiceTaxNote;
use App\Models\RecoveryOffer;
use App\Models\User;
use App\Models\Website;
use App\Owner\SystemStatus;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Schema;
use Illuminate\Support\Str;
use Tests\TestCase;

/** Income against the tax limits (docs/REVENUE_WATCH.md). Amounts of payments are in hundredths, limits in forints. */
class RevenueWatchTest extends TestCase
{
    use RefreshDatabase;

    private int $number = 0;

    protected function setUp(): void
    {
        parent::setUp();
        $this->travelTo('2027-06-01 10:00:00');
    }

    private function paid(string $country, string $buyer, int $amount, string $currency = 'HUF', ?int $huf = null, string $at = '2027-05-01 10:00:00', string $treatment = 'hu_exempt'): BillingInvoice
    {
        $n = ++$this->number;
        $customer = Customer::factory()->create();
        $identity = CustomerBillingIdentity::forceCreate(['customer_id' => $customer->id, 'version' => 1, 'source' => 'checkout_webhook', 'customer_type' => $buyer,
            'legal_name' => 'Secret Buyer', 'country_code' => $country, 'declared_business_status' => $buyer === 'company', 'verification_status' => 'not_required']);
        $invoice = BillingInvoice::create(['stripe_invoice_id' => 'in_'.$n, 'customer_id' => $customer->id, 'amount_paid' => $amount, 'currency' => $currency, 'invoice_status' => 'paid', 'paid_at' => $at]);
        InvoiceTaxNote::forceCreate(['billing_invoice_id' => $invoice->id, 'billing_identity_id' => $identity->id, 'country_code' => $country, 'state' => 'ready', 'treatment' => $treatment, 'huf_amount' => $huf]);

        return $invoice;
    }

    private function refund(array $attributes): void
    {
        $n = ++$this->number;
        BillingReconciliationMarker::create($attributes + ['kind' => 'refund', 'stripe_object_id' => 'ch_'.$n, 'status' => 'open', 'stripe_event_id' => 'evt_'.$n, 'last_stripe_event_id' => 'evt_'.$n, 'last_stripe_event_at' => now()]);
    }

    private function watch(): RevenueWatch
    {
        return app(RevenueWatch::class);
    }

    public function test_each_buyer_counts_in_the_right_limit_and_in_whole_forints(): void
    {
        $this->paid('HU', 'individual', 1_899_000);                                              // 18,990 HUF
        $this->paid('HU', 'company', 2_899_000);                                                 // 28,990 HUF
        $this->paid('DE', 'company', 4_900, 'EUR', 19_000, treatment: 'eu_reverse_charge');      // neither
        $this->paid('CH', 'company', 4_900, 'EUR', 19_000, treatment: 'outside_scope');          // neither
        $this->paid('AT', 'individual', 4_900, 'EUR', 19_000);                                   // both
        $this->paid('FR', 'company', 4_900, 'EUR', 20_000);                                      // no valid number, invoiced like a private buyer: both
        $this->paid('IT', 'individual', 4_900, 'EUR');                                           // both, forints not known yet

        $indicators = $this->watch()->indicators(2027);
        $this->assertSame([86_980, 22_000_000, 0, 1, false], array_values($indicators['exemption']));
        $this->assertSame([39_000, 3_100_000, 1, 1, false], array_values($indicators['eu_private']));
        $this->assertCount(7, $this->watch()->groups(2027));
    }

    public function test_refunds_are_taken_off_in_proportion_and_unlinked_ones_are_named(): void
    {
        $half = $this->paid('AT', 'individual', 5_000, 'EUR', 20_000);
        $this->refund(['billing_invoice_id' => $half->id, 'amount' => 2_500, 'currency' => 'EUR']);
        $whole = $this->paid('HU', 'individual', 1_899_000);
        $this->refund(['billing_invoice_id' => $whole->id, 'amount' => 1_899_000, 'currency' => 'HUF']);
        $this->refund(['stripe_payment_intent_id' => 'pi_nobody', 'amount' => 100, 'currency' => 'HUF']);

        $this->assertSame(10_000, $this->watch()->indicators(2027)['exemption']['huf']);
        $this->assertSame(1, $this->watch()->unlinkedRefunds());
    }

    public function test_paid_recovery_offers_count_as_hungarian_income(): void
    {
        $customer = Customer::factory()->create();
        (new RecoveryOffer)->forceFill(['uuid' => (string) Str::uuid(), 'customer_id' => $customer->id, 'website_id' => Website::factory()->for($customer)->create()->id, 'title' => 'Cleanup', 'scope' => 'Cleanup',
            'currency' => 'HUF', 'amount' => 5_000_000, 'paid_amount' => 5_000_000, 'valid_until' => now()->addDay(), 'status' => 'paid', 'paid_at' => now(), 'stripe_payment_intent_id' => 'pi_offer'])->save();
        $this->assertSame(50_000, $this->watch()->indicators(2027)['exemption']['huf']);
        $this->refund(['stripe_payment_intent_id' => 'pi_offer', 'amount' => 1_000_000, 'currency' => 'HUF']);
        $this->assertSame([40_000, 0], [$this->watch()->indicators(2027)['exemption']['huf'], $this->watch()->unlinkedRefunds()]);
    }

    public function test_the_year_is_the_hungarian_one(): void
    {
        $this->paid('HU', 'individual', 100_000, at: '2026-12-31 22:59:59');
        $this->paid('HU', 'individual', 200_000, at: '2026-12-31 23:00:00');
        $this->assertSame([1_000, 2_000], [$this->watch()->indicators(2026)['exemption']['huf'], $this->watch()->indicators(2027)['exemption']['huf']]);
    }

    public function test_the_system_page_asks_for_attention_from_eighty_percent(): void
    {
        $status = fn () => collect(app(SystemStatus::class)->checks())->firstWhere('key', 'revenue_watch')->status;
        $this->paid('HU', 'individual', 1_759_999_900); // 17,599,999 HUF of 22 million
        $this->assertSame(HealthStatus::Healthy, $status());
        $this->paid('HU', 'individual', 100);
        $this->assertSame(HealthStatus::Attention, $status());
    }

    public function test_what_cannot_be_read_is_not_healthy(): void
    {
        Schema::drop('invoice_tax_notes');
        $checks = collect(app(SystemStatus::class)->checks())->keyBy('key');
        $this->assertSame([HealthStatus::Unknown, HealthStatus::Unknown], [$checks['invoice_data']->status, $checks['revenue_watch']->status]);
    }

    public function test_last_year_counts_for_the_eu_limit_and_a_year_without_a_limit_is_said_so(): void
    {
        $this->paid('AT', 'individual', 800_000, 'EUR', 3_000_000, at: '2026-05-01 10:00:00');
        $this->assertFalse($this->watch()->indicators(2027)['eu_private']['attention']);
        $this->assertTrue($this->watch()->needsAttention(2027));
        $this->assertFalse($this->watch()->needsAttention(2028));
        $this->assertSame([null, false], [$this->watch()->indicators(2035)['exemption']['percent'], $this->watch()->indicators(2035)['exemption']['attention']]);
    }

    public function test_only_the_owner_sees_the_page_and_it_names_no_buyer(): void
    {
        $this->get(route('owner.billing.revenue-watch'))->assertRedirect(route('owner.login'));
        $this->paid('AT', 'individual', 4_900, 'EUR');
        $owner = User::factory()->create(['role' => User::ROLE_OWNER, 'email_verified_at' => now()]);
        $this->actingAs($owner, 'owner')->get(route('owner.billing.revenue-watch'))->assertOk()->assertSee('49.00 EUR')->assertSee('1 payment in a foreign currency is missing')->assertDontSee('Secret Buyer');
        $this->get(route('owner.billing.revenue-watch', ['year' => 2026]))->assertOk()->assertSee(__('owner.revenue_watch.empty'));
    }
}
