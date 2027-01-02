<?php

namespace Tests\Feature;

use App\Billing\RevenueWatch;
use App\Checkout\CheckoutStatus;
use App\Connector\HealthStatus;
use App\Invoicing\EuSalesList;
use App\Invoicing\InvoiceTreatment;
use App\Mail\EuSalesListDue;
use App\Mail\OwnerPaymentReceived;
use App\Models\AdminAuditEvent;
use App\Models\BillingReconciliationMarker;
use App\Models\CheckoutIntent;
use App\Models\Customer;
use App\Models\InvoiceTaxNote;
use App\Models\Subscription;
use App\Models\User;
use App\Owner\SystemStatus;
use App\Tax\CustomerBillingIdentityService;
use App\Tax\Vat\VatNumberProvider;
use App\Tax\Vat\VatProviderResult;
use App\Tax\Vat\VatProviderUnavailable;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Carbon;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Mail;
use LogicException;
use PHPUnit\Framework\Attributes\DataProvider;
use Tests\Concerns\SendsStripeWebhooks;
use Tests\TestCase;

/** What the hand-made invoice of each payment must say (docs/INVOICE_DATA.md). */
class InvoiceDataTest extends TestCase
{
    use RefreshDatabase, SendsStripeWebhooks;

    private object $vies;

    private User $owner;

    protected function setUp(): void
    {
        parent::setUp();
        $this->travelTo('2027-01-10 09:00:00');
        $this->useWebhookSecret();
        Mail::fake();
        config(['mail.notices.owner_payment' => true]);
        $this->owner = User::factory()->create(['role' => User::ROLE_OWNER, 'email_verified_at' => now()]);
        $this->vies = new class implements VatNumberProvider
        {
            public mixed $answer;

            public int $asked = 0;

            public function validate(string $countryCode, string $number): VatProviderResult
            {
                $this->asked++;

                return $this->answer instanceof VatProviderResult ? $this->answer : throw $this->answer;
            }
        };
        $this->vies->answer = new VatProviderResult(true, null, null, 'BEISPIEL  GMBH', "Musterstr. 1\n10115 BERLIN");
        $this->app->instance(VatNumberProvider::class, $this->vies);
    }

    /** @param array<string, mixed> $buyer */
    private function order(array $buyer = []): CheckoutIntent
    {
        $intent = CheckoutIntent::create($buyer + [
            'status' => CheckoutStatus::CheckoutCreated, 'email' => 'buyer@company.example', 'first_name' => 'Anna', 'last_name' => 'Beispiel',
            'customer_type' => 'company', 'company_name' => 'Beispiel GmbH', 'country' => 'DE', 'tax_id' => 'DE123456789',
            'billing_address' => ['line1' => 'Musterstr. 1', 'postal_code' => '10115', 'city' => 'Berlin'],
            'product_type' => 'wordpress', 'plan' => 'business', 'interval' => 'monthly', 'market' => 'eu', 'currency' => 'EUR', 'amount' => 4900,
            'tax_treatment' => 'undetermined', 'stripe_price_id' => 'price_x', 'stripe_checkout_session_id' => 'cs_test_1',
        ]);
        $this->stripeEvent('checkout.session.completed', ['id' => 'cs_test_1', 'object' => 'checkout.session', 'client_reference_id' => $intent->uuid,
            'payment_status' => 'paid', 'customer' => 'cus_test_1', 'subscription' => 'sub_test_1'])->assertStatus(204);

        return $intent;
    }

    private function pay(CheckoutIntent $intent, string $id = 'in_1', int $amount = 4900, string $currency = 'eur'): ?InvoiceTaxNote
    {
        $this->stripeEvent('invoice.paid', ['id' => $id, 'object' => 'invoice', 'status' => 'paid', 'customer' => 'cus_test_1', 'subscription' => 'sub_test_1',
            'amount_paid' => $amount, 'total' => $amount, 'subtotal' => $amount, 'currency' => $currency, 'billing_reason' => 'subscription_cycle',
            'status_transitions' => ['paid_at' => now()->timestamp], 'metadata' => ['checkout_intent' => $intent->uuid]], 'evt_'.$id)->assertStatus(204);

        return InvoiceTaxNote::query()->whereHas('billingInvoice', fn ($query) => $query->where('stripe_invoice_id', $id))->first();
    }

    private function asOwner(): static
    {
        return $this->actingAs($this->owner, 'owner');
    }

    private function assertNote(InvoiceTaxNote $note, string $state, ?InvoiceTreatment $treatment, array $reasons): void
    {
        $this->assertSame([$state, $treatment, $reasons], [$note->state, $note->treatment, (array) $note->reasons]);
    }

    public function test_a_hungarian_payment_is_ready_at_once_and_the_notice_carries_the_text(): void
    {
        $note = $this->pay($this->order(['country' => 'HU', 'customer_type' => 'individual', 'company_name' => null, 'tax_id' => null, 'currency' => 'HUF', 'market' => 'hu']), amount: 1899000, currency: 'huf');

        $this->assertNote($note, 'ready', InvoiceTreatment::HungarianExempt, []);
        $this->assertSame(0, $this->vies->asked);
        Mail::assertSent(OwnerPaymentReceived::class, 1);
        Mail::assertSent(OwnerPaymentReceived::class, function (OwnerPaymentReceived $mail) {
            $html = $mail->render();
            $this->assertStringContainsString('alanyi adómentes', $html);
            $this->assertStringContainsString('AAM', $html);

            return true;
        });

        $this->asOwner()->post(route('owner.billing.invoice-data.record', $note), ['invoice_number' => 'WPCG-2027-1', 'invoice_date' => '2027-01-10'])->assertSessionHasNoErrors();
        $this->assertSame(18990, $note->refresh()->huf_amount);
    }

    public function test_when_the_exemption_ends_hungarian_invoices_wait_for_a_decision(): void
    {
        config(['invoice_tax.seller_vat_exempt' => false]);
        $this->assertNote($this->pay($this->order(['country' => 'HU', 'tax_id' => null])), 'decision', null, ['seller_not_exempt']);
    }

    public function test_an_eu_company_is_checked_at_every_payment(): void
    {
        $intent = $this->order();
        $first = $this->pay($intent);
        $this->assertNote($first, 'ready', InvoiceTreatment::EuReverseCharge, []);
        $this->assertSame('BEISPIEL  GMBH', $first->vatValidation->provider_name);
        $this->pay($intent); // the same event again
        $this->assertSame([1, 1], [$this->vies->asked, InvoiceTaxNote::count()]);

        // No longer valid at the renewal: the invoice stops, the Owner is told, the service goes on.
        $this->travel(31)->days();
        $this->vies->answer = new VatProviderResult(false);
        $status = Subscription::sole()->status;
        $second = $this->pay($intent, 'in_2');
        $this->assertNote($second, 'decision', null, ['vat_number_invalid']);
        $this->assertSame($status, Subscription::sole()->status);
        $this->assertDatabaseHas('admin_audit_events', ['event' => 'billing_tax.invoice_data_stopped', 'subject_key' => $second->uuid]);
        Mail::assertSent(OwnerPaymentReceived::class, function (OwnerPaymentReceived $mail) {
            $html = $mail->invoice->stripe_invoice_id === 'in_2' ? $mail->render() : '';
            $this->assertStringNotContainsString('123456789', $html);
            $this->assertStringNotContainsString('Beispiel', $html);

            return str_contains($html, 'Do not issue the invoice yet') && str_contains($html, 'not valid now');
        });

        // Reverse charge is not offered and not accepted; after the correction the new check opens it.
        $this->asOwner()->get(route('owner.billing.invoice-data.index', ['filter' => 'decision']))->assertOk()->assertDontSee('value="eu_reverse_charge"', false);
        $this->post(route('owner.billing.invoice-data.decide', $second), ['treatment' => 'eu_reverse_charge', 'seen' => $second->seen()])->assertSessionHas('owner_error');
        $this->post(route('owner.billing.invoice-data.record', $second), ['invoice_number' => 'X-1', 'invoice_date' => '2027-02-10', 'huf_amount' => 19000])->assertSessionHas('owner_error');
        $this->vies->answer = new VatProviderResult(true, null, null, 'Beispiel GmbH', 'Musterstr. 1, 10115 Berlin');
        $this->post(route('owner.billing.invoice-data.recheck', $second))->assertSessionHas('status');
        $this->assertNote($second->refresh(), 'ready', InvoiceTreatment::EuReverseCharge, []);
    }

    public function test_no_answer_from_vies_is_asked_again_and_never_counts_as_valid(): void
    {
        $this->vies->answer = new VatProviderUnavailable('down');
        $note = $this->pay($this->order());
        $this->assertNote($note, 'checking', null, []);
        Mail::assertNotSent(OwnerPaymentReceived::class);

        $this->artisan('billing:invoice-data:check')->expectsOutputToContain('0 payment(s)')->assertSuccessful();
        $this->travel(61)->minutes();
        $this->artisan('billing:invoice-data:check')->expectsOutputToContain('1 payment(s)')->assertSuccessful();
        $this->assertNote($note->refresh(), 'checking', null, []);
        $this->travel(24)->hours();
        $this->artisan('billing:invoice-data:check')->assertSuccessful();
        $this->assertNote($note->refresh(), 'decision', null, ['vat_check_unavailable']);
        Mail::assertSent(OwnerPaymentReceived::class, 1);
    }

    /** @return array<string, array{array<string, mixed>, ?array{?string, ?string}, string, ?InvoiceTreatment, list<string>}> */
    public static function buyers(): array
    {
        $rc = InvoiceTreatment::EuReverseCharge;

        return [
            'no name and address' => [[], [null, null], 'decision', $rc, ['name_missing', 'address_missing']],
            'other name' => [[], ['Other GmbH', '10115 Berlin'], 'decision', $rc, ['name_differs']],
            'other address' => [[], ['Beispiel GmbH', '80331 München'], 'decision', $rc, ['address_differs']],
            'accents and case' => [['company_name' => 'Müller & Söhne', 'billing_address' => ['line1' => 'A 1', 'postal_code' => '80331', 'city' => 'München']], ['MUELLER & SOEHNE', '80331 MUENCHEN'], 'ready', $rc, []],
            'postal code only inside other numbers' => [['billing_address' => ['line1' => 'A 1', 'postal_code' => '1010', 'city' => 'Berlin']], ['Beispiel GmbH', 'Gasse 10/10, 1020 Berlin'], 'decision', $rc, ['address_differs']],
            'postal code written apart' => [['country' => 'NL', 'tax_id' => 'NL123456789B01', 'billing_address' => ['line1' => 'A 1', 'postal_code' => '1234AB', 'city' => 'Den Haag']], ['Beispiel GmbH', "A 1\n1234 AB DEN HAAG"], 'ready', $rc, []],
            'Canary Islands' => [['country' => 'ES', 'tax_id' => 'ESB12345678', 'billing_address' => ['line1' => 'A 1', 'postal_code' => '35001', 'city' => 'Las Palmas']], ['Beispiel GmbH', '35001 Las Palmas'], 'decision', $rc, ['special_territory']],
            'Swiss company' => [['country' => 'CH', 'tax_id' => 'CHE-123.456.788'], null, 'decision', InvoiceTreatment::OutsideScope, ['swiss_register']],
            'Swiss company, wrong UID' => [['country' => 'CH', 'tax_id' => 'CHE-123.456.789'], null, 'decision', null, ['swiss_uid_invalid']],
            'private buyer in the EU' => [['customer_type' => 'individual', 'company_name' => null, 'tax_id' => null], null, 'ready', InvoiceTreatment::HungarianExempt, []],
            'private buyer with a tax number' => [['customer_type' => 'individual', 'company_name' => null], null, 'decision', InvoiceTreatment::HungarianExempt, ['private_or_business']],
            'private buyer on the Canary Islands' => [['country' => 'ES', 'customer_type' => 'individual', 'company_name' => null, 'tax_id' => null, 'billing_address' => ['line1' => 'A 1', 'postal_code' => '35001', 'city' => 'Las Palmas']], null, 'decision', InvoiceTreatment::HungarianExempt, ['special_territory']],
            'private buyer in Switzerland' => [['country' => 'CH', 'customer_type' => 'individual', 'company_name' => null, 'tax_id' => null], null, 'decision', null, ['private_buyer_abroad']],
            'country not on sale' => [['country' => 'US'], null, 'decision', null, ['country_not_on_sale']],
            'malformed number' => [['tax_id' => 'x'], null, 'decision', null, ['vat_number_invalid']],
        ];
    }

    #[DataProvider('buyers')]
    public function test_doubts_go_to_a_person(array $buyer, ?array $register, string $state, ?InvoiceTreatment $treatment, array $reasons): void
    {
        if ($register) {
            $this->vies->answer = new VatProviderResult(true, null, null, $register[0], $register[1]);
        }
        $this->assertNote($this->pay($this->order($buyer)), $state, $treatment, $reasons);
        $this->assertSame($register ? 1 : 0, $this->vies->asked);
    }

    public function test_a_private_eu_buyer_goes_to_a_person_near_the_limit_and_when_the_total_is_not_known(): void
    {
        $intent = $this->order(['customer_type' => 'individual', 'company_name' => null, 'tax_id' => null]);
        $first = $this->pay($intent);
        $this->assertNote($first, 'ready', InvoiceTreatment::HungarianExempt, []);
        $record = fn (int $huf) => $this->asOwner()->post(route('owner.billing.invoice-data.record', $first), ['invoice_number' => 'W-1', 'invoice_date' => now()->toDateString(), 'huf_amount' => $huf])->assertSessionHas('status');
        // Recorded 2,457,949 and the new payment of 49 EUR at the cautious 450 stay under 80% (2,480,000); one forint more does not.
        $record(2_457_949);
        $this->assertNote($this->pay($intent, 'in_2'), 'ready', InvoiceTreatment::HungarianExempt, []);
        InvoiceTaxNote::query()->latest('id')->first()->billingInvoice->forceFill(['amount_paid' => 0])->save();
        $record(2_457_950);
        $this->assertNote($this->pay($intent, 'in_3'), 'decision', null, ['eu_private_limit']);
        $record(19_000);
        $this->assertNote($this->pay($intent, 'in_4'), 'ready', InvoiceTreatment::HungarianExempt, []);

        // No forint total for more than a week: nobody knows how near the limit is.
        $this->travel(9)->days();
        $this->assertNote($this->pay($intent, 'in_5'), 'decision', null, ['eu_private_limit']);

        config(['invoice_tax.seller_vat_exempt' => false]);
        $this->assertNote($this->pay($intent, 'in_6'), 'decision', null, ['seller_not_exempt']);
    }

    public function test_private_eu_payments_without_a_forint_total_count_before_they_are_recorded(): void
    {
        $intent = $this->order(['customer_type' => 'individual', 'company_name' => null, 'tax_id' => null]);
        $states = [];
        foreach (range(1, 4) as $i) { // 1,590 EUR each: four pass 80% of 10,000 EUR at the cautious rate
            $states[] = $this->pay($intent, 'in_'.$i, 159000)->state;
        }
        $this->assertSame(['ready', 'ready', 'ready', 'decision'], $states);

        // Two at the same time: a note nobody has assessed yet counts for the other.
        InvoiceTaxNote::query()->whereHas('billingInvoice', fn ($query) => $query->where('stripe_invoice_id', 'in_4'))->sole()
            ->forceFill(['state' => 'checking', 'country_code' => null, 'treatment' => null, 'reasons' => []])->save();
        $this->assertNote($this->pay($intent, 'in_5', 100), 'decision', null, ['eu_private_limit']);
        $this->assertFalse(app(RevenueWatch::class)->euPrivateSurelyBelowLimit((int) now()->year));
        config(['revenue_watch.cautious_huf_rates' => []]);
        $this->assertFalse(app(RevenueWatch::class)->euPrivateSurelyBelowLimit((int) now()->year));
    }

    public function test_a_decision_is_used_again_only_while_everything_is_the_same(): void
    {
        $this->vies->answer = new VatProviderResult(true, null, null, null, null);
        $intent = $this->order();
        $first = $this->pay($intent);
        $this->asOwner()->post(route('owner.billing.invoice-data.decide', $first), ['treatment' => 'eu_reverse_charge', 'seen' => $first->seen()])->assertSessionHas('status');
        $this->assertSame($this->owner->id, $first->refresh()->decided_by);

        $second = $this->pay($intent, 'in_2');
        $this->assertSame(['ready', $first->id, null], [$second->state, $second->same_as_note_id, $second->decided_at]);

        // VIES now names someone: a new doubt.
        $this->vies->answer = new VatProviderResult(true, null, null, 'Other GmbH', null);
        $this->assertSame('decision', $this->pay($intent, 'in_3')->state);

        // New billing details: a new look, with the details of today.
        $this->vies->answer = new VatProviderResult(true, null, null, null, null);
        $customer = Customer::sole();
        app(CustomerBillingIdentityService::class)->snapshotProfile($customer, ['customer_type' => 'company', 'company_name' => 'Neue GmbH', 'country_code' => 'AT', 'tax_id' => 'ATU12345678', 'billing_address' => ['line1' => 'B 2', 'postal_code' => '1010', 'city' => 'Wien']]);
        $moved = $this->pay($intent, 'in_4');
        $this->assertNote($moved, 'decision', InvoiceTreatment::EuReverseCharge, ['country_changed', 'name_missing', 'address_missing']);
        $this->assertSame('Neue GmbH', $moved->billingIdentity->legal_name);
    }

    public function test_a_decision_can_be_changed_and_later_payments_follow_the_last_one(): void
    {
        $decide = fn (InvoiceTaxNote $note, string $treatment) => $this->asOwner()->post(route('owner.billing.invoice-data.decide', $note), ['treatment' => $treatment, 'seen' => $note->refresh()->seen()]);
        $intent = $this->order(['country' => 'CH', 'tax_id' => 'CHE-123.456.788']);
        $first = $this->pay($intent);
        $decide($first, 'outside_scope')->assertSessionHas('status');
        $this->post(route('owner.billing.invoice-data.record', $first), ['invoice_number' => 'W-1', 'invoice_date' => '2027-01-10', 'huf_amount' => 19000]);

        // Asking again withdraws: the earlier decision is not used, here or for the next payment, until a person decides.
        $this->travel(1)->minutes();
        $second = $this->pay($intent, 'in_2');
        $this->assertSame($first->id, $second->same_as_note_id);
        $this->post(route('owner.billing.invoice-data.recheck', $second));
        $this->assertNote($second->refresh(), 'decision', InvoiceTreatment::OutsideScope, ['swiss_register']);
        $this->assertSame('decision', $this->pay($intent, 'in_3')->state);
        $this->travel(1)->minutes();
        $decide($second, 'other')->assertSessionHas('status');
        $this->assertNote($this->pay($intent, 'in_4'), 'decision', InvoiceTreatment::OutsideScope, ['decided_differently', 'swiss_register']);

        // An invoiced payment too, with a trace; a decision on something no longer shown is refused.
        $this->travel(1)->minutes();
        $old = $first->refresh()->seen();
        $decide($first, 'other')->assertSessionHas('status');
        $this->assertSame([InvoiceTreatment::Other, 'W-1'], [$first->refresh()->treatment, $first->invoice_number]);
        $this->assertSame('outside_scope', AdminAuditEvent::query()->where('event', 'billing_tax.invoice_data_decided')->latest('id')->first()->data['treatment_before']);
        $this->post(route('owner.billing.invoice-data.decide', $first), ['treatment' => 'outside_scope', 'seen' => $old])->assertSessionHas('owner_error', __('owner.invoice_data.errors.invoice_data_changed'));
    }

    public function test_a_confirmed_number_does_not_overrule_a_different_decision(): void
    {
        $intent = $this->order();
        $note = $this->pay($intent);
        $this->asOwner()->post(route('owner.billing.invoice-data.decide', $note), ['treatment' => 'other', 'seen' => $note->seen()])->assertSessionHas('status');
        $second = $this->pay($intent, 'in_2');
        $this->assertNote($second, 'decision', InvoiceTreatment::EuReverseCharge, ['decided_differently']);
        $this->assertSame(HealthStatus::Attention, collect(app(SystemStatus::class)->checks())->firstWhere('key', 'invoice_data')->status);

        // Asked again and left open: the next payment waits as well.
        $this->travel(1)->minutes();
        $this->post(route('owner.billing.invoice-data.recheck', $second));
        $this->assertNote($this->pay($intent, 'in_3'), 'decision', InvoiceTreatment::EuReverseCharge, ['decision_open']);
    }

    public function test_a_check_the_owner_asked_for_is_announced_when_it_ends_later(): void
    {
        $this->vies->answer = new VatProviderResult(true, null, null, null, null);
        $note = $this->pay($this->order());
        $this->vies->answer = new VatProviderUnavailable('down');
        $this->asOwner()->post(route('owner.billing.invoice-data.recheck', $note));
        $this->assertSame('checking', $note->refresh()->state);
        $this->assertStringContainsString('Do not issue the invoice yet', (new OwnerPaymentReceived(Subscription::sole(), $note->billingInvoice))->render());
        Mail::assertSent(OwnerPaymentReceived::class, 1);
        $this->vies->answer = new VatProviderResult(true, null, null, 'Beispiel GmbH', '10115 Berlin');
        $this->travel(61)->minutes();
        $this->artisan('billing:invoice-data:check')->assertSuccessful();
        $this->assertSame('ready', $note->refresh()->state);
        Mail::assertSent(OwnerPaymentReceived::class, 2);
    }

    public function test_a_check_that_breaks_waits_and_then_goes_to_the_owner(): void
    {
        config(['invoice_tax.special_territories.DE' => '/(']); // breaks our own code, not VIES
        $note = $this->pay($this->order());
        $this->assertSame('checking', $note->state);
        $this->assertTrue($note->next_check_at->gt(now()->addMinutes(50)));
        $this->travel(25)->hours();
        $this->artisan('billing:invoice-data:check')->assertSuccessful();
        $this->assertNote($note->refresh(), 'decision', null, ['check_failed']);
        Mail::assertSent(OwnerPaymentReceived::class, 1);
    }

    public function test_a_payment_without_invoice_data_gets_it_from_the_scheduled_run(): void
    {
        $note = $this->pay($this->order());
        DB::table('invoice_tax_notes')->delete();
        DB::table('billing_invoices')->update(['customer_id' => null]);
        DB::table('billing_email_outbox')->delete();
        Mail::fake();
        $this->artisan('billing:invoice-data:check')->assertSuccessful();
        $this->assertSame(0, InvoiceTaxNote::count());
        $this->travel(20)->minutes();
        $this->artisan('billing:invoice-data:check')->assertSuccessful();
        $this->assertNote(InvoiceTaxNote::sole(), 'ready', InvoiceTreatment::EuReverseCharge, []);
        Mail::assertSent(OwnerPaymentReceived::class, 1);
    }

    public function test_the_page_opens_one_payment(): void
    {
        $intent = $this->order();
        [$first, $second] = [$this->pay($intent), $this->pay($intent, 'in_2')];
        $this->asOwner()->get(route('owner.billing.invoice-data.index', ['note' => $first->uuid]))->assertOk()->assertSee($first->uuid)->assertDontSee($second->uuid)->assertDontSee(__('owner.invoice_data.closed'));
        $this->get(route('owner.billing.eu-sales.index', ['month' => ['x']]))->assertOk();
    }

    public function test_half_forints_are_rounded_as_shown(): void
    {
        $note = $this->pay($this->order(['country' => 'HU', 'tax_id' => null, 'currency' => 'HUF', 'market' => 'hu']), amount: 764150, currency: 'huf');
        $this->asOwner()->post(route('owner.billing.invoice-data.record', $note), ['invoice_number' => 'W-1', 'invoice_date' => '2027-01-10']);
        $this->assertSame(7642, $note->refresh()->huf_amount);
    }

    public function test_payments_count_in_the_hungarian_month(): void
    {
        $intent = $this->order();
        $this->travelTo('2027-01-31 22:59:59');
        $this->pay($intent);
        $this->travelTo('2027-01-31 23:00:00');
        $this->pay($intent, 'in_2');
        $this->assertSame([1, 2], [app(EuSalesList::class)->missing(Carbon::parse('2027-01-01')), app(EuSalesList::class)->missing(Carbon::parse('2027-02-01'))]);
    }

    public function test_the_monthly_list_holds_the_issued_reverse_charge_invoices_of_the_month(): void
    {
        $intent = $this->order(['company_name' => '=Beispiel GmbH']);
        [$january, $february, $open] = [$this->pay($intent), $this->pay($intent, 'in_2'), $this->pay($intent, 'in_3')];
        $record = fn (InvoiceTaxNote $note, array $data) => $this->asOwner()->post(route('owner.billing.invoice-data.record', $note), $data + ['invoice_number' => 'WPCG-1', 'invoice_date' => '2027-01-10', 'huf_amount' => '19000']);
        $record($january, ['invoice_date' => '2027-02-11'])->assertSessionHasErrors('invoice_date');
        $record($january, ['huf_amount' => ''])->assertSessionHasErrors('huf_amount');
        $record($january, ['invoice_number' => '=1+1'])->assertSessionHasErrors('invoice_number');
        $record($january, [])->assertSessionHasNoErrors();
        $this->travelTo('2027-02-05 07:10:00');
        $record($february, ['invoice_number' => 'WPCG-2', 'invoice_date' => '2027-02-01'])->assertSessionHasNoErrors();
        BillingReconciliationMarker::create(['kind' => 'refund', 'stripe_object_id' => 'ch_1', 'billing_invoice_id' => $january->billing_invoice_id, 'status' => 'open', 'currency' => 'EUR', 'amount' => 4900, 'stripe_event_id' => 'evt_refund', 'last_stripe_event_at' => now(), 'last_stripe_event_id' => 'evt_refund']);

        $page = $this->get(route('owner.billing.eu-sales.index'))->assertOk()->assertSee('WPCG-1')->assertDontSee('WPCG-2')->assertSee('DE123456789')->assertSee(__('owner.eu_sales.refund'));
        $page->assertSee('1 payment from the EU has no recorded invoice yet');
        $csv = $this->get(route('owner.billing.eu-sales.index', ['month' => '2027-01', 'format' => 'csv']))->assertOk()->assertHeader('Cache-Control', 'no-store, private')->getContent();
        $this->assertStringContainsString("DE123456789;\"'=Beispiel GmbH\";WPCG-1;2027-01-10;EUR;49.00;19000;yes", $csv);
        $this->assertStringNotContainsString('WPCG-2', $csv);

        Mail::fake();
        $this->artisan('billing:eu-sales:remind')->assertSuccessful();
        $this->artisan('billing:eu-sales:remind')->assertSuccessful();
        Mail::assertSent(EuSalesListDue::class, 1);
        Mail::assertSent(EuSalesListDue::class, fn (EuSalesListDue $mail) => $mail->hasTo($this->owner->email) && [$mail->month, $mail->invoices, $mail->missing] === ['2027-01', 1, 1] && str_contains($mail->render(), '2027-01'));
        $this->assertSame($open->id, InvoiceTaxNote::query()->toDo()->sole()->id);
    }

    public function test_no_reminder_without_anything_to_report_or_outside_its_days(): void
    {
        $this->artisan('billing:eu-sales:remind')->assertSuccessful();
        $this->pay($this->order());
        foreach (['2027-02-02 07:10:00', '2027-02-21 07:10:00'] as $day) {
            $this->travelTo($day);
            $this->artisan('billing:eu-sales:remind')->assertSuccessful();
        }
        config(['mail.notices.owner_payment' => false]);
        $this->travelTo('2027-02-05 07:10:00');
        $this->artisan('billing:eu-sales:remind')->assertSuccessful();
        Mail::assertNotSent(EuSalesListDue::class);
        $this->assertSame('2027-01', EuSalesList::dueMonth()->format('Y-m'));
    }

    public function test_only_the_owner_reaches_the_pages_and_the_evidence_stays(): void
    {
        $note = $this->pay($this->order());
        $customer = Customer::sole()->user;
        foreach ([null, $customer] as $user) {
            if ($user) {
                $this->actingAs($user);
            }
            $this->get(route('owner.billing.invoice-data.index'))->assertRedirect(route('owner.login'));
            $this->get(route('owner.billing.eu-sales.index'))->assertRedirect(route('owner.login'));
            $this->post(route('owner.billing.invoice-data.recheck', $note))->assertRedirect(route('owner.login'));
        }
        $this->asOwner()->get(route('owner.billing.invoice-data.index'))->assertOk()->assertSee('fordított adózás')->assertSee('EUFAD37')->assertSee('Musterstr. 1');
        $this->post(route('owner.billing.invoice-data.record', $note), ['invoice_number' => 'WPCG-1', 'invoice_date' => '2027-01-10', 'huf_amount' => 19000]);
        $this->post(route('owner.billing.invoice-data.recheck', $note))->assertSessionHas('owner_error');
        $log = json_encode(AdminAuditEvent::query()->where('subject_type', 'invoice_tax_note')->get());
        $this->assertStringContainsString('WPCG-1', $log);
        $this->assertStringNotContainsString('123456789', $log);
        $this->assertStringNotContainsString('Beispiel', $log);

        $this->expectException(LogicException::class);
        $note->delete();
    }

    public function test_missing_billing_details_go_to_the_owner_at_once(): void
    {
        $intent = $this->order();
        DB::table('subscriptions')->update(['billing_identity_id' => null]);
        DB::table('checkout_intents')->update(['billing_identity_id' => null]);
        DB::table('customer_billing_identities')->delete();
        $note = $this->pay($intent);
        $this->assertNote($note, 'decision', null, ['billing_details_missing']);
        $this->asOwner()->get(route('owner.billing.invoice-data.index'))->assertOk()->assertSee(__('owner.invoice_data.no_details'));
    }

    public function test_an_incomplete_address_waits_for_a_person_each_time(): void
    {
        $intent = $this->order(['country' => 'HU', 'tax_id' => null]);
        app(CustomerBillingIdentityService::class)->snapshotProfile(Customer::sole(), ['customer_type' => 'individual', 'first_name' => 'Anna', 'last_name' => 'Minta', 'country_code' => 'HU', 'billing_address' => ['line1' => 'A 1', 'city' => 'Pécs']]);
        $note = $this->pay($intent);
        $this->assertNote($note, 'decision', InvoiceTreatment::HungarianExempt, ['address_incomplete']);
        $this->asOwner()->post(route('owner.billing.invoice-data.decide', $note), ['treatment' => 'hu_exempt', 'seen' => $note->seen()])->assertSessionHas('status');
        $this->assertSame('decision', $this->pay($intent, 'in_2')->state);
    }

    public function test_a_free_invoice_needs_no_invoice_data(): void
    {
        $this->assertNull($this->pay($this->order(), amount: 0));
        $this->assertSame(0, DB::table('invoice_tax_notes')->count());
    }
}
