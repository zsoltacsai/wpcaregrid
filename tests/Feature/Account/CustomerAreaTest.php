<?php

namespace Tests\Feature\Account;

use App\Billing\SubscriptionStatus;
use App\Checkout\CheckoutGateway;
use App\Checkout\StripeCheckoutGateway;
use App\Models\CheckoutIntent;
use App\Models\Customer;
use App\Models\Subscription;
use App\Models\Website;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Lang;
use Tests\Fakes\FakeCheckoutGateway;
use Tests\TestCase;

class CustomerAreaTest extends TestCase
{
    use RefreshDatabase;

    public function test_dashboard_shows_real_subscription_data(): void
    {
        $customer = Customer::factory()->withUser()->create(['first_name' => 'Anna']);
        $subscription = Subscription::factory()->for($customer)->create(['current_period_end' => '2026-10-25 10:00:00']);

        $this->actingAs($customer->user)->get(route('account.dashboard'))
            ->assertOk()
            ->assertSee('Welcome back, Anna')
            ->assertSee('Business — WordPress')
            ->assertSee('Active')
            ->assertSee('25 Oct 2026')
            ->assertSee('0 connected')
            ->assertSee(__('account.dashboard.setup_text'))
            ->assertSee(route('account.websites.create'))
            ->assertDontSee('Demo data');
    }

    public function test_dashboard_always_links_to_the_customer_website_list_in_both_locales(): void
    {
        $customer = Customer::factory()->withUser()->create();
        $user = $customer->user;
        $this->actingAs($user);

        foreach (['en', 'hu'] as $locale) {
            $user->forceFill(['locale' => $locale])->save();

            $this->get(route('account.dashboard'))
                ->assertOk()
                ->assertSee(route('account.websites.index'))
                ->assertSee(Lang::get('account.dashboard.view_websites', [], $locale));
        }

        Website::factory()->for($customer)->create();

        foreach (['en', 'hu'] as $locale) {
            $user->forceFill(['locale' => $locale])->save();

            $this->get(route('account.dashboard'))
                ->assertOk()
                ->assertSee(route('account.websites.index'))
                ->assertSee(Lang::get('account.dashboard.view_websites', [], $locale));
        }
    }

    public function test_dashboard_explains_a_pending_subscription_without_activating_it(): void
    {
        $customer = Customer::factory()->withUser()->create();
        Subscription::factory()->for($customer)->status(SubscriptionStatus::Pending)->create(['current_period_end' => null]);

        $this->actingAs($customer->user)->get(route('account.dashboard'))
            ->assertOk()
            ->assertSee(__('account.dashboard.confirming'))
            ->assertDontSee('Connect your first website');
    }

    public function test_dashboard_warns_about_payment_problems(): void
    {
        $customer = Customer::factory()->withUser()->create();
        Subscription::factory()->for($customer)->status(SubscriptionStatus::PastDue)->create();

        $this->actingAs($customer->user)->get(route('account.dashboard'))
            ->assertSee(__('account.dashboard.payment_problem'))
            ->assertSee('Past due');
    }

    public function test_subscription_page_shows_all_billing_details(): void
    {
        $customer = Customer::factory()->withUser()->create();
        Subscription::factory()->for($customer)->create([
            'product_type' => 'woocommerce', 'plan' => 'secure', 'interval' => 'annual', 'amount' => 39900000,
            'current_period_start' => '2026-09-25', 'current_period_end' => '2027-09-25', 'cancel_at_period_end' => true,
        ]);

        $this->actingAs($customer->user)->get(route('account.subscription'))
            ->assertOk()
            ->assertSee('WooCommerce')
            ->assertSee('Secure')
            ->assertSee('Annual')
            ->assertSee('HUF')
            ->assertSee('399,000')
            ->assertSee('25 Sep 2026 – 25 Sep 2027')
            ->assertSee('Ends on 25 Sep 2027')
            ->assertSee(__('account.subscription.manage_note'));
    }

    public function test_billing_and_profile_pages(): void
    {
        $customer = Customer::factory()->withUser()->create(['company_name' => 'Acme Kft.', 'customer_type' => 'company', 'tax_id' => 'HU12345678', 'country_code' => 'HU']);

        $this->actingAs($customer->user);
        $this->get(route('account.billing'))->assertOk()->assertSee('Acme Kft.')->assertSee('HU12345678')->assertSee('Hungary');
        $this->get(route('account.profile'))->assertOk()->assertSee('value="Acme Kft."', false);

        $this->put(route('account.profile.update'), ['first_name' => '', 'last_name' => 'X', 'customer_type' => 'company', 'company_name' => '', 'country_code' => 'ZZ'])
            ->assertSessionHasErrors(['first_name', 'company_name', 'country_code']);
    }

    public function test_profile_renders_the_address_fields_and_requires_them_only_for_checkout(): void
    {
        $customer = Customer::factory()->withUser()->create([
            'billing_address' => ['line1' => 'Teszt utca 9.', 'line2' => null, 'postal_code' => '1024', 'city' => 'Budapest'],
        ]);
        $this->actingAs($customer->user);
        $values = ['address_line1' => 'Teszt utca 9.', 'postal_code' => '1024', 'city' => 'Budapest'];
        $checkout = ['continue_checkout' => 1, 'product' => 'woocommerce', 'plan' => 'secure', 'interval' => 'annual'];

        foreach ([[[], false], [$checkout, true]] as [$query, $required]) {
            $html = $this->get(route('account.profile', $query))->assertOk()->getContent();
            // An uncompiled component tag would reach the browser as text and hide the field.
            $this->assertStringNotContainsString('<x-', $html);

            foreach ($values as $name => $value) {
                $this->assertSame(1, preg_match('/<input\b[^>]*\bname="'.$name.'"[^>]*>/', $html, $input), $name);
                $this->assertStringContainsString('value="'.$value.'"', $input[0]);
                $this->assertSame($required, str_contains($input[0], 'required="required"'), $name);
            }
        }
    }

    public function test_the_language_chosen_on_the_profile_page_is_saved_on_the_login(): void
    {
        $user = Customer::factory()->withUser()->create()->user;
        $user->forceFill(['locale' => 'en'])->save();
        $payload = ['first_name' => 'Anna', 'last_name' => 'Teszt', 'customer_type' => 'individual', 'country_code' => 'HU'];

        $this->actingAs($user)->put(route('account.profile.update'), $payload + ['locale' => 'hu'])->assertSessionHasNoErrors();
        $this->assertSame('hu', $user->fresh()->locale);

        $this->actingAs($user->fresh())->put(route('account.profile.update'), $payload + ['locale' => 'xx'])->assertSessionHasErrors('locale');
        $this->assertSame('hu', $user->fresh()->locale);
    }

    public function test_logged_in_checkout_is_linked_to_the_account(): void
    {
        $customer = Customer::factory()->withUser()->create(['email' => 'anna@company.example', 'stripe_customer_id' => 'cus_known']);
        foreach (config('pricing.prices') as $i => $price) {
            config(["pricing.prices.{$i}.stripe_price_id" => "price_{$i}"]);
        }
        $gateway = new FakeCheckoutGateway;
        $this->app->instance(CheckoutGateway::class, $gateway);

        $this->actingAs($customer->user)->post(route('checkout.store'), [
            'product' => 'wordpress', 'plan' => 'basic', 'interval' => 'monthly',
            // A different email in the form is ignored for a logged-in customer.
            'email' => 'someone-else@company.example', 'first_name' => 'X', 'last_name' => 'Y', 'country' => 'HU', 'currency' => 'HUF',
        ])->assertStatus(303);

        $intent = CheckoutIntent::sole();
        $this->assertSame($customer->id, $intent->customer_id);
        $this->assertSame('anna@company.example', $intent->email);

        $parameters = (new StripeCheckoutGateway('sk_test_x'))->sessionParameters($intent, null);
        $this->assertSame('cus_known', $parameters['customer']);
        $this->assertArrayNotHasKey('customer_email', $parameters);
    }

    public function test_incomplete_billing_profile_continues_to_the_selected_checkout_after_valid_save(): void
    {
        $customer = Customer::factory()->withUser()->create(['billing_address' => null]);
        $this->actingAs($customer->user);
        $profileUrl = route('account.profile', ['continue_checkout' => 1, 'product' => 'woocommerce', 'plan' => 'secure', 'interval' => 'annual']);

        $this->get($profileUrl)->assertOk()
            ->assertSee(__('account.profile.checkout_required'))
            ->assertSee('name="continue_checkout" value="1"', false);

        $this->from($profileUrl)->put(route('account.profile.update'), [
            'continue_checkout' => '1', 'product' => 'woocommerce', 'plan' => 'secure', 'interval' => 'annual',
            'first_name' => $customer->first_name, 'last_name' => $customer->last_name,
            'customer_type' => 'individual', 'country_code' => 'HU',
            'address_line1' => '', 'postal_code' => '', 'city' => '',
        ])->assertSessionHasErrors(['address_line1', 'postal_code', 'city']);

        $this->from($profileUrl)->put(route('account.profile.update'), [
            'continue_checkout' => '1', 'product' => 'woocommerce', 'plan' => 'secure', 'interval' => 'annual',
            'first_name' => $customer->first_name, 'last_name' => $customer->last_name,
            'customer_type' => 'individual', 'country_code' => 'HU',
            'address_line1' => 'Teszt utca 9.', 'postal_code' => '1024', 'city' => 'Budapest',
        ])->assertRedirect(route('checkout.show', ['product' => 'woocommerce', 'plan' => 'secure', 'interval' => 'annual']));

        $this->assertSame('Teszt utca 9.', $customer->fresh()->billing_address['line1']);
    }
}
