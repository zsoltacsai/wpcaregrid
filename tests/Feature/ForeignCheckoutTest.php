<?php

namespace Tests\Feature;

use App\Checkout\CheckoutGateway;
use App\Models\CheckoutIntent;
use App\Models\Customer;
use App\Models\Promotion;
use App\Models\PromotionReservation;
use App\Models\VatValidation;
use App\Pricing\PricingCatalog;
use App\Privacy\ShortRetention;
use App\Release\BuyerEligibility;
use App\Tax\SwissUid;
use App\Tax\Vat\VatNumberNormalization;
use App\Tax\Vat\VatNumberProvider;
use App\Tax\Vat\VatProviderResult;
use App\Tax\Vat\VatProviderUnavailable;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\RateLimiter;
use InvalidArgumentException;
use PHPUnit\Framework\Attributes\DataProvider;
use Tests\Fakes\FakeCheckoutGateway;
use Tests\TestCase;

/** Orders from abroad: who may order, the business declaration, the identifier and its check (docs/PUBLIC_PURCHASE.md, "Foreign buyers"). */
class ForeignCheckoutTest extends TestCase
{
    use RefreshDatabase;

    private FakeCheckoutGateway $gateway;

    /** Stands in for VIES; `answer` is a result or an exception, `asked` counts the questions. */
    private object $vies;

    protected function setUp(): void
    {
        parent::setUp();
        config(['foreign_sales.enforced' => true]);
        foreach (array_keys(config('pricing.prices')) as $i) {
            config(["pricing.prices.{$i}.stripe_price_id" => 'price_'.$i]);
        }
        app()->forgetInstance(PricingCatalog::class);
        $this->app->instance(CheckoutGateway::class, $this->gateway = new FakeCheckoutGateway);
        $this->vies = new class implements VatNumberProvider
        {
            public mixed $answer;

            /** @var list<string> */
            public array $asked = [];

            public function validate(string $countryCode, string $number): VatProviderResult
            {
                $this->asked[] = $countryCode.$number;

                return $this->answer instanceof VatProviderResult ? $this->answer : throw $this->answer;
            }
        };
        $this->vies->answer = new VatProviderResult(true, '2026-12-23', null, 'Beispiel GmbH', 'Musterstr. 1');
        $this->app->instance(VatNumberProvider::class, $this->vies);
        $this->withCookie(config('session.cookie'), str_repeat('b', 40));
    }

    private function submit(array $overrides = [])
    {
        return $this->from(route('checkout.show', ['product' => 'wordpress', 'plan' => 'business', 'interval' => 'monthly']))
            ->post(route('checkout.store'), $overrides + [
                'product' => 'wordpress', 'plan' => 'business', 'interval' => 'monthly', 'email' => 'buyer@company.example',
                'first_name' => 'Anna', 'last_name' => 'Beispiel', 'customer_type' => 'company', 'company_name' => 'Beispiel GmbH',
                'tax_id' => 'DE 123456789', 'business_purpose' => '1', 'country' => 'DE', 'address_line1' => 'Musterstr. 1',
                'postal_code' => '10115', 'city' => 'Berlin', 'currency' => 'EUR',
            ]);
    }

    private function assertRefused($response, string $field, string $reason): void
    {
        $response->assertSessionHasErrors([$field => __('checkout.errors.'.$reason)]);
        $this->assertSame(0, CheckoutIntent::count());
        $this->assertSame([], $this->gateway->created);
    }

    public function test_an_eu_company_with_a_confirmed_vat_number_can_order_and_the_evidence_is_kept(): void
    {
        $this->submit()->assertRedirectContains('checkout.stripe.com');

        $intent = CheckoutIntent::sole();
        $this->assertNotNull($intent->business_purpose_declared_at);
        $this->assertSame('Beispiel GmbH', $intent->vatValidation->provider_name);
        $this->assertSame('123456789', $intent->vatValidation->vat_identifier);
        $this->assertSame(['DE123456789'], $this->vies->asked);
        $this->assertStringNotContainsString('123456789', json_encode(DB::table('vat_validations')->first()));
        $this->assertStringNotContainsString('Beispiel', json_encode(DB::table('vat_validations')->first()));
    }

    public function test_a_repeated_submit_uses_the_same_order_and_the_same_confirmation(): void
    {
        $this->submit()->assertRedirect();
        $this->submit()->assertRedirectContains('checkout.stripe.com');
        $this->assertSame(1, CheckoutIntent::count());
        $this->assertCount(1, $this->gateway->created);
        $this->assertCount(1, $this->vies->asked);

        // Later the number is asked again: yesterday's answer says nothing about today.
        $this->travel(16)->minutes();
        $this->submit(['email' => 'second@company.example'])->assertRedirectContains('checkout.stripe.com');
        $this->assertCount(2, $this->vies->asked);
    }

    public function test_private_buyers_order_from_the_eu_without_a_number_and_are_refused_elsewhere(): void
    {
        $private = ['customer_type' => 'individual', 'company_name' => null, 'tax_id' => null, 'business_purpose' => null];
        $this->assertRefused($this->submit(['country' => 'CH'] + $private), 'customer_type', 'foreign_companies_only');

        // Anything but a clear yes keeps them out of the EU too.
        foreach ([false, null, 'yes'] as $closed) {
            config(['foreign_sales.eu_private_buyers' => $closed]);
            $this->assertRefused($this->submit($private), 'customer_type', 'foreign_companies_only');
        }
        config(['foreign_sales.eu_private_buyers' => true]);

        // A tick in the form of a private buyer is not a business declaration.
        $this->submit(['business_purpose' => '1'] + $private)->assertRedirectContains('checkout.stripe.com');
        $intent = CheckoutIntent::sole();
        $this->assertSame(['individual', 'DE', 'EUR'], [$intent->customer_type, $intent->country, $intent->currency]);
        $this->assertNull($intent->business_purpose_declared_at);
        $this->assertNull($intent->vat_validation_id);
        $this->assertSame([], $this->vies->asked);

        // A company stays bound: no number, no order.
        $this->submit(['tax_id' => null, 'email' => 'other@company.example'])->assertSessionHasErrors('tax_id');
        $this->assertSame(1, CheckoutIntent::count());
    }

    public function test_countries_outside_the_list_are_closed_for_everyone(): void
    {
        foreach (array_keys((array) __('countries')) as $country) {
            $listed = $country === 'HU' || in_array($country, [...config('foreign_sales.eu_company_countries'), 'CH'], true);
            $this->assertSame($listed, app(BuyerEligibility::class)->allowsCountry($country), $country);
        }
        $this->assertRefused($this->submit(['country' => 'GB', 'currency' => 'GBP']), 'country', 'market_not_available');
        $this->assertFalse(app(BuyerEligibility::class)->allowsCountry('XI'));
        $this->assertCount(26, config('foreign_sales.eu_company_countries'));
        $this->assertSame([], array_diff(config('foreign_sales.eu_company_countries'), array_keys((array) __('countries'))));
        $page = $this->get(route('checkout.show', ['product' => 'wordpress', 'plan' => 'business', 'interval' => 'monthly']))->assertOk();
        $page->assertSee('value="DE"', false)->assertSee('value="CH"', false)->assertDontSee('value="GB"', false)->assertSee(__('checkout.legal.business_purpose'))
            ->assertSee(__('checkout.tax_note_foreign'));
    }

    public function test_the_business_declaration_is_required_and_kept_only_for_buyers_from_abroad(): void
    {
        $this->assertRefused($this->submit(['business_purpose' => null]), 'business_purpose', 'business_purpose_required');
        $this->assertRefused($this->submit(['business_purpose' => '0']), 'business_purpose', 'business_purpose_required');

        $this->submit(['country' => 'HU', 'currency' => 'HUF', 'tax_id' => null])->assertRedirectContains('checkout.stripe.com');
        $intent = CheckoutIntent::sole();
        $this->assertNull($intent->business_purpose_declared_at);
        $this->assertNull($intent->vat_validation_id);
        $this->assertSame([], $this->vies->asked);
    }

    public function test_hungarian_private_buyers_order_as_before(): void
    {
        $this->submit(['country' => 'HU', 'currency' => 'HUF', 'customer_type' => 'individual', 'company_name' => null, 'tax_id' => null, 'business_purpose' => null])
            ->assertRedirectContains('checkout.stripe.com');
    }

    public function test_a_number_that_is_missing_malformed_or_not_valid_stops_the_order(): void
    {
        foreach (['x', 'FR12345678901', '!!'] as $number) {
            $this->assertRefused($this->submit(['tax_id' => $number]), 'tax_id', 'vat_number_invalid');
        }
        $this->assertSame([], $this->vies->asked);

        $this->vies->answer = new VatProviderResult(false);
        $this->assertRefused($this->submit(), 'tax_id', 'vat_number_invalid');
        $this->assertCount(1, $this->vies->asked);
    }

    public function test_no_answer_from_vies_is_neither_valid_nor_invalid(): void
    {
        $promotion = Promotion::create(['code' => 'WELCOME', 'stripe_promotion_code_id' => 'promo_test_welcome', 'discount_type' => 'percent',
            'percent_off' => '10.00', 'max_redemptions' => 1, 'max_redemptions_per_customer' => 1]);
        $this->vies->answer = new VatProviderUnavailable('down');
        $this->assertRefused($this->submit(['promotion_code' => $promotion->code]), 'tax_id', 'vat_check_unavailable');
        $this->assertSame(0, PromotionReservation::count());

        // Available again: the same buyer simply goes on.
        $this->vies->answer = new VatProviderResult(true);
        $this->submit()->assertRedirectContains('checkout.stripe.com');
        $this->assertNull(CheckoutIntent::sole()->vatValidation->provider_name);
    }

    public function test_many_questions_from_many_visitors_stop_before_vies(): void
    {
        config(['foreign_sales.vies_per_minute' => 1]);
        $this->submit()->assertRedirectContains('checkout.stripe.com');
        $this->submit(['email' => 'other@company.example', 'tax_id' => 'DE987654321'])
            ->assertSessionHasErrors(['tax_id' => __('checkout.errors.vat_check_unavailable')]);
        $this->assertCount(1, $this->vies->asked);
        RateLimiter::clear('vies:checkout');
    }

    public function test_greek_and_french_numbers_are_asked_in_the_form_vies_knows(): void
    {
        $this->submit(['country' => 'GR', 'tax_id' => 'EL123456789'])->assertRedirectContains('checkout.stripe.com');
        $this->submit(['country' => 'FR', 'tax_id' => 'FR AB 123456789', 'email' => 'fr@company.example'])->assertRedirectContains('checkout.stripe.com');
        $this->assertSame(['EL123456789', 'FRAB123456789'], $this->vies->asked);

        $this->expectException(InvalidArgumentException::class);
        app(VatNumberNormalization::class)->normalize('DE', 'FRAB123456789');
    }

    #[DataProvider('swissIdentifiers')]
    public function test_swiss_company_identifiers(string $input, ?string $expected): void
    {
        $this->assertSame($expected, SwissUid::normalize($input));
    }

    public static function swissIdentifiers(): array
    {
        return [
            ['CHE-123.456.788', 'CHE-123.456.788'], ['che123456788', 'CHE-123.456.788'], ['CHE-123.456.788 MWST', 'CHE-123.456.788'],
            ['CHE-123.456.789', null], ['CHE-123.456', null], ['123456788', null], ['', null], ["CHE-123.456.788\nX", null],
        ];
    }

    public function test_a_swiss_company_orders_with_its_identifier_and_without_vies(): void
    {
        $this->assertRefused($this->submit(['country' => 'CH', 'tax_id' => 'CHE-123.456.789']), 'tax_id', 'swiss_uid_invalid');
        $this->submit(['country' => 'CH', 'tax_id' => 'CHE-123.456.788'])->assertRedirectContains('checkout.stripe.com');
        $intent = CheckoutIntent::sole();
        $this->assertNotNull($intent->business_purpose_declared_at);
        $this->assertNull($intent->vat_validation_id);
        $this->assertSame([], $this->vies->asked);
    }

    public function test_a_signed_in_customer_is_checked_with_the_details_on_file(): void
    {
        $customer = Customer::factory()->withUser()->create(['country_code' => 'DE', 'customer_type' => 'company', 'company_name' => 'Beispiel GmbH',
            'tax_identifier_encrypted' => null, 'billing_address' => ['line1' => 'Musterstr. 1', 'postal_code' => '10115', 'city' => 'Berlin']]);
        $this->actingAs($customer->user);

        // No number on file: to the profile, where it can be entered. A number in the request is not used.
        $profile = $this->submit()->assertRedirectContains(route('account.profile'))->headers->get('Location');
        $this->get($profile)->assertOk()
            ->assertSee(__('account.profile.checkout_missing', ['fields' => __('checkout.fields.business_tax_id')]))
            ->assertSee(__('checkout.fields.business_tax_id_hint'))
            ->assertDontSee(__('account.profile.tax_id').' <span', false);
        $this->assertSame([], $this->vies->asked);

        // Saving without it names the field; saving with it leads back to the order.
        $save = fn (?string $number) => $this->from($profile)->put(route('account.profile.update'), ['continue_checkout' => '1', 'product' => 'wordpress', 'plan' => 'business',
            'interval' => 'monthly', 'first_name' => 'Anna', 'last_name' => 'Beispiel', 'customer_type' => 'company', 'company_name' => 'Beispiel GmbH', 'country_code' => 'DE',
            'tax_id' => $number, 'address_line1' => 'Musterstr. 1', 'postal_code' => '10115', 'city' => 'Berlin']);
        $save('')->assertRedirect($profile)->assertSessionHasErrors(['tax_id' => __('checkout.errors.business_tax_id_required')]);
        $save('DE111111111')->assertRedirectContains(route('checkout.show'));
        $customer->refresh();
        $this->actingAs($customer->user->fresh());
        $this->submit(['business_purpose' => null])->assertSessionHasErrors('business_purpose');
        $this->submit(['country' => 'HU', 'currency' => 'HUF'])->assertSessionHasErrors(['country' => __('checkout.errors.country_differs_from_profile')]);
        // The error page leads to the profile and from there back to this order, and the profile then has nothing to miss.
        $this->get(route('checkout.show', ['product' => 'wordpress', 'plan' => 'business', 'interval' => 'monthly']))->assertOk()
            ->assertSee('continue_checkout=1', false)->assertSee(__('checkout.identity.change_profile'));
        $this->get($profile)->assertOk()->assertSee(__('account.profile.checkout_return'));
        $this->submit()->assertRedirectContains('checkout.stripe.com');
        $this->assertSame(['DE111111111'], $this->vies->asked);
        $this->assertSame($customer->id, CheckoutIntent::sole()->customer_id);

        // A private account from abroad stays private, whatever the request says; where only companies may order it is refused.
        $private = Customer::factory()->withUser()->create(['country_code' => 'DE', 'customer_type' => 'individual',
            'billing_address' => ['line1' => 'Musterstr. 2', 'postal_code' => '10115', 'city' => 'Berlin']]);
        $this->actingAs($private->user);
        config(['foreign_sales.eu_private_buyers' => false]);
        $this->submit()->assertSessionHasErrors(['country' => __('checkout.errors.foreign_companies_only')]);
        $this->assertSame(1, CheckoutIntent::count());
        config(['foreign_sales.eu_private_buyers' => true]);
        $this->submit()->assertRedirectContains('checkout.stripe.com');
        $order = CheckoutIntent::query()->latest('id')->first();
        $this->assertSame(['individual', null, null], [$order->customer_type, $order->business_purpose_declared_at, $order->vat_validation_id]);
        $this->assertSame(['DE111111111'], $this->vies->asked);
    }

    public function test_the_identifier_is_asked_for_by_name_and_the_declaration_is_visible_after_an_error(): void
    {
        $this->assertRefused($this->submit(['tax_id' => '']), 'tax_id', 'business_tax_id_required');
        $this->submit(['business_purpose' => null])->assertSessionHasErrors('business_purpose');
        // Without JavaScript nothing removes x-cloak, so the box must not carry it once it is needed.
        $html = $this->get(route('checkout.show', ['product' => 'wordpress', 'plan' => 'business', 'interval' => 'monthly']))->assertOk()->getContent();
        $this->assertMatchesRegularExpression('/<div x-show="foreignCompany"\s*>/', html_entity_decode($html));
    }

    public function test_a_check_made_for_another_customer_is_not_evidence_for_this_order(): void
    {
        $this->submit()->assertRedirect();
        $identity = Customer::factory()->create()->id;
        $other = DB::table('customer_billing_identities')->insertGetId(['customer_id' => $identity, 'version' => 1, 'customer_type' => 'company', 'legal_name' => 'Other GmbH',
            'country_code' => 'DE', 'source' => 'profile', 'verification_status' => 'not_required', 'created_at' => now(), 'updated_at' => now()]);
        DB::table('vat_validations')->update(['customer_billing_identity_id' => $other]);
        $this->submit(['email' => 'second@company.example'])->assertRedirectContains('checkout.stripe.com');
        $this->assertCount(2, $this->vies->asked);
    }

    public function test_one_visitor_cannot_use_up_the_questions_of_everyone(): void
    {
        config(['foreign_sales.vies_per_visitor' => 2]);
        $this->vies->answer = new VatProviderResult(false);
        foreach (['DE100000001', 'DE100000002'] as $number) {
            $this->submit(['tax_id' => $number])->assertSessionHasErrors(['tax_id' => __('checkout.errors.vat_number_invalid')]);
        }
        $this->submit(['tax_id' => 'DE100000003'])->assertSessionHasErrors(['tax_id' => __('checkout.errors.vat_check_unavailable')]);
        $this->vies->answer = new VatProviderResult(true);
        $this->withServerVariables(['REMOTE_ADDR' => '203.0.113.9'])->submit()->assertRedirectContains('checkout.stripe.com');
    }

    public function test_the_production_profile_always_follows_the_rules_and_the_main_switch_stays_the_lock(): void
    {
        config(['foreign_sales.enforced' => false, 'marketing_release.profile' => 'production_owner', 'marketing_release.production_owner_enabled' => true,
            'marketing_release.production_owner_email' => 'owner@example.com', 'marketing_release.production_pilot_enabled' => true,
            'marketing_release.production_pilot_emails' => ['pilot@example.com'], 'marketing_release.production_pilot_stripe_live_approved' => true,
            'marketing_release.production_foreign_sales_enabled' => false,
            'services.stripe.secret' => 'sk_live_abc', 'services.stripe.key' => 'pk_live_abc', 'services.stripe.webhook_secret' => 'whsec_abc',
            'services.stripe.allow_live_mode' => true, 'services.stripe.mode' => 'live']);
        $buyers = fn () => app(BuyerEligibility::class);
        $this->assertTrue($buyers()->applies());
        $this->assertTrue($buyers()->allowsCountry('HU'));
        $this->assertFalse($buyers()->allowsCountry('DE'));
        config(['marketing_release.production_foreign_sales_enabled' => true]);
        $this->assertTrue($buyers()->allowsCountry('DE'));
        $this->assertTrue($buyers()->bindsCompanies('DE'));
        $this->assertFalse($buyers()->companiesOnly('DE'));
        $this->assertTrue($buyers()->companiesOnly('CH'));
        $this->assertFalse($buyers()->allowsCountry('US'));
    }

    public function test_without_the_rules_other_profiles_keep_their_behaviour(): void
    {
        config(['foreign_sales.enforced' => false]);
        $this->submit(['customer_type' => 'individual', 'tax_id' => null, 'business_purpose' => null])->assertRedirectContains('checkout.stripe.com');
        $this->assertSame([], $this->vies->asked);
    }

    public function test_checks_of_unpaid_orders_go_with_them_and_those_of_paid_orders_stay(): void
    {
        config(['privacy.short_retention.enabled' => true]);
        $this->submit()->assertRedirect();
        $this->submit(['email' => 'paid@company.example', 'tax_id' => 'DE222222222'])->assertRedirect();
        $paid = CheckoutIntent::where('email', 'paid@company.example')->sole();
        $paid->forceFill(['status' => 'completed', 'completed_at' => now()])->save();
        $this->vies->answer = new VatProviderResult(false);
        $this->submit(['email' => 'refused@company.example', 'tax_id' => 'DE333333333'])->assertSessionHasErrors('tax_id');
        $this->assertSame(3, VatValidation::count());

        $this->travel(89)->days();
        $this->assertSame(0, app(ShortRetention::class)->apply(100)['unpaid_order_vat_checks']);
        $this->travel(2)->days();
        $done = app(ShortRetention::class)->apply(100);
        $this->assertSame([1, 2], [$done['unpaid_orders'], $done['unpaid_order_vat_checks']]);
        $this->assertSame([$paid->vat_validation_id], VatValidation::pluck('id')->all());
    }
}
