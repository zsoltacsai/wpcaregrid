<?php

namespace Tests\Feature;

use App\Billing\ProvisionCustomer;
use App\Billing\SubscriptionStatus;
use App\Checkout\CheckoutGateway;
use App\Checkout\CheckoutOfferResolver;
use App\Connector\HealthStatus;
use App\Http\Middleware\EnsureInvitedPilotCustomer;
use App\Jobs\ProcessBillingEmailOutboxJob;
use App\Mail\OrderConfirmation;
use App\Mail\OwnerPaymentReceived;
use App\Mail\WithdrawalMails;
use App\Mail\WithdrawalReceipt;
use App\Mail\WithdrawalReceivedOwner;
use App\Models\BillingEmailOutbox;
use App\Models\BillingInvoice;
use App\Models\CheckoutIntent;
use App\Models\Customer;
use App\Models\LegalDocumentAcceptance;
use App\Models\LegalDocumentVersion;
use App\Models\Subscription;
use App\Models\User;
use App\Models\WithdrawalStatement;
use App\Notifications\CustomerPasswordReset;
use App\Owner\SystemStatus;
use App\Pricing\Exceptions\MarketNotAvailable;
use App\Pricing\PriceSelection;
use App\Pricing\PricingCatalog;
use App\Release\BackupSchedulerGate;
use App\Release\ProductionPilot;
use App\Release\PublicPurchase;
use App\Tax\Vat\VatNumberProvider;
use App\Tax\Vat\VatProviderResult;
use Illuminate\Database\Eloquent\Collection;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Http\Request;
use Illuminate\Support\Carbon;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Hash;
use Illuminate\Support\Facades\Mail;
use Illuminate\Support\Facades\Notification;
use Illuminate\Support\Facades\Password;
use Illuminate\Support\Facades\Queue;
use Illuminate\Support\Str;
use PHPUnit\Framework\Attributes\DataProvider;
use Symfony\Component\HttpKernel\Exception\NotFoundHttpException;
use Tests\Fakes\FakeCheckoutGateway;
use Tests\TestCase;

/** The public purchase on production: closed by default, opened only by every precondition together (docs/PUBLIC_PURCHASE.md). */
class PublicPurchaseTest extends TestCase
{
    use RefreshDatabase;

    /** Everything the open state needs, on the live-money production pilot. */
    private function ready(array $overrides = [], bool $documents = true): void
    {
        config($overrides + [
            'marketing_release.profile' => 'production_owner',
            'marketing_release.production_owner_enabled' => true,
            'marketing_release.production_owner_email' => 'owner@example.com',
            'marketing_release.production_pilot_enabled' => true,
            'marketing_release.production_pilot_emails' => ['pilot@example.com'],
            'marketing_release.production_pilot_stripe_live_approved' => true,
            'marketing_release.production_public_checkout_enabled' => true,
            'marketing_release.production_customer_portal_open' => true,
            'marketing_release.production_foreign_sales_enabled' => false,
            'services.stripe.secret' => 'sk_live_abc', 'services.stripe.key' => 'pk_live_abc',
            'services.stripe.allow_live_mode' => true, 'services.stripe.mode' => 'live', 'services.stripe.webhook_secret' => 'whsec_abc',
            'backup.scheduler.enabled' => true, 'backup.scheduler.all_websites' => true, 'backup.scheduler.website_ids' => null,
            'backup.service_end_deletion.enabled' => true,
            'privacy.short_retention.enabled' => true,
            'privacy.account_closing.enabled' => true,
            'platform_backup.expiry_deletion.enabled' => true,
            'mail.notices.owner_payment' => true,
        ]);
        if ($documents) {
            foreach (['en', 'hu'] as $locale) {
                $this->document('terms_of_service', $locale, 'acceptance_required_before_checkout');
                $this->document('privacy_notice', $locale);
                $this->document('cookie_notice', $locale);
                $this->document('dpa', $locale, 'acceptance_required_before_checkout');
            }
        }
    }

    private function document(string $type, string $locale, string $mode = 'notice_only'): LegalDocumentVersion
    {
        return LegalDocumentVersion::query()->create([
            'document_type' => $type, 'version' => 1, 'locale' => $locale, 'title' => 'Synthetic '.$type, 'body' => '<p>Synthetic</p>',
            'content_sha256' => hash('sha256', $type.$locale), 'status' => 'published', 'acceptance_mode' => $mode,
            'effective_at' => now('UTC')->subMinute(), 'published_at' => now('UTC')->subMinute(), 'audiences' => ['all'],
        ]);
    }

    private function allows(string $method, string $path, array $data = []): bool
    {
        return app(ProductionPilot::class)->allowsRequest(Request::create('https://wpcaregrid.com'.$path, $method, $data));
    }

    private function passesMiddleware(string $scope, ?string $postedEmail, ?User $user = null): bool
    {
        $request = Request::create('/x', 'POST', $postedEmail === null ? [] : ['email' => $postedEmail]);
        $request->setUserResolver(fn () => $user);
        try {
            (new EnsureInvitedPilotCustomer)->handle($request, fn () => response('', 204), $scope);

            return true;
        } catch (NotFoundHttpException) {
            return false;
        }
    }

    public function test_the_switches_are_off_by_default(): void
    {
        foreach (['production_public_checkout_enabled', 'production_customer_portal_open', 'production_foreign_sales_enabled'] as $key) {
            $this->assertFalse(config('marketing_release.'.$key), $key);
        }
        $this->assertFalse(config('mail.notices.owner_payment'));
        $this->assertFalse(config('backup.scheduler.all_websites'));
        $this->assertFalse(app(PublicPurchase::class)->open());
    }

    public function test_with_every_precondition_a_stranger_may_start_a_checkout_and_nothing_else_opens(): void
    {
        $this->ready();
        $this->assertSame([], app(PublicPurchase::class)->problems());
        $this->assertTrue($this->allows('POST', '/checkout', ['email' => 'stranger@example.com']));
        $this->assertTrue($this->passesMiddleware('purchase', 'stranger@example.com'));
        $this->assertTrue($this->allows('POST', '/account/websites/purchase'));
        $this->assertFalse($this->passesMiddleware('purchase', null));
        foreach ([['GET', '/checkout'], ['GET', '/register'], ['POST', '/register'], ['GET', '/operator'], ['POST', '/account/subscriptions/abc/change'],
            ['GET', '/account/subscriptions/abc/cancel'], ['POST', '/account/privacy/export'], ['POST', '/account/offers/x/pay'],
            ['POST', '/account/websites/abc/backups/def/restore']] as [$method, $path]) {
            $this->assertFalse($this->allows($method, $path), $method.' '.$path);
        }
    }

    /** @return array<string, array{array<string, mixed>, string}> */
    public static function missingPreconditions(): array
    {
        return [
            'pilot' => [['marketing_release.production_pilot_enabled' => false], 'pilot_closed'],
            'stripe test mode' => [['marketing_release.production_pilot_stripe_live_approved' => false, 'services.stripe.secret' => 'sk_test_a',
                'services.stripe.key' => 'pk_test_a', 'services.stripe.allow_live_mode' => false, 'services.stripe.mode' => 'test'], 'stripe_not_live'],
            'mixed stripe keys' => [['services.stripe.secret' => 'sk_test_a'], 'pilot_closed'],
            'portal' => [['marketing_release.production_customer_portal_open' => false], 'customer_portal_closed'],
            'backups off' => [['backup.scheduler.enabled' => false], 'backup_scheduler_switch_off'],
            'backups for listed sites only' => [['backup.scheduler.all_websites' => false, 'backup.scheduler.website_ids' => '0a1b2c3d-0000-4000-8000-000000000001'], 'backup_scheduler_limited_to_list'],
            'no deletion after the contract' => [['backup.service_end_deletion.enabled' => false], 'backup_deletion_after_service_end_off'],
            'technical data kept too long' => [['privacy.short_retention.enabled' => false], 'short_data_retention_off'],
            'accounts kept open' => [['privacy.account_closing.enabled' => false], 'account_closing_off'],
            'platform backups kept too long' => [['platform_backup.expiry_deletion.enabled' => false], 'platform_backup_expiry_off'],
            'owner notice' => [['mail.notices.owner_payment' => false], 'owner_payment_notice_off'],
        ];
    }

    #[DataProvider('missingPreconditions')]
    public function test_each_missing_precondition_keeps_the_sale_closed(array $overrides, string $code): void
    {
        $this->ready($overrides);
        $this->assertContains($code, app(PublicPurchase::class)->problems());
        $this->assertFalse($this->allows('POST', '/checkout', ['email' => 'stranger@example.com']));
        $this->assertFalse($this->passesMiddleware('purchase', 'stranger@example.com') && config('marketing_release.production_pilot_enabled'));
        $this->assertFalse($this->allows('POST', '/account/websites/purchase'));
    }

    public function test_legal_texts_are_required_in_every_language_with_acceptance_before_checkout(): void
    {
        $this->ready(documents: false);
        $purchase = app(PublicPurchase::class);
        $this->assertEqualsCanonicalizing(['terms_missing_en', 'privacy_missing_en', 'cookies_missing_en', 'dpa_missing_en', 'terms_missing_hu', 'privacy_missing_hu', 'cookies_missing_hu', 'dpa_missing_hu'], $purchase->problems());
        foreach (['en', 'hu'] as $locale) {
            $this->document('privacy_notice', $locale);
            $this->document('cookie_notice', $locale);
        }
        $this->document('dpa', 'en', 'acceptance_required_before_checkout');
        $hungarianDpa = $this->document('dpa', 'hu');
        $this->document('terms_of_service', 'en', 'acceptance_required_before_checkout');
        $hungarian = $this->document('terms_of_service', 'hu');
        $this->assertSame(['terms_acceptance_not_required_hu', 'dpa_acceptance_not_required_hu'], $purchase->problems());
        $hungarianDpa->forceFill(['acceptance_mode' => 'acceptance_required_before_checkout'])->saveQuietly();
        $hungarian->forceFill(['acceptance_mode' => 'acceptance_required_before_checkout'])->saveQuietly();
        $this->assertTrue($purchase->open());
    }

    public function test_pausing_the_sale_keeps_paying_customers_in_the_portal(): void
    {
        $this->ready(['marketing_release.production_public_checkout_enabled' => false]);
        $customer = new User(['email' => 'stranger@example.com']);
        $this->assertTrue($this->passesMiddleware('portal', null, $customer));
        $this->assertFalse($this->passesMiddleware('purchase', null, $customer));
        // A signed-in stranger cannot pass by posting an invited decoy address.
        $this->assertFalse($this->passesMiddleware('purchase', 'pilot@example.com', $customer));
        foreach (['/account/subscriptions/abc/cancel', '/account/subscriptions/abc/reactivate', '/account/billing/payment-method'] as $path) {
            $this->assertTrue($this->allows('POST', $path), $path);
        }
        config(['marketing_release.production_customer_portal_open' => false]);
        $this->assertFalse($this->passesMiddleware('portal', null, $customer));
        $this->assertTrue($this->passesMiddleware('portal', null, new User(['email' => 'pilot@example.com'])));
        $this->assertFalse($this->allows('POST', '/account/subscriptions/abc/cancel'));
    }

    public function test_live_foreign_purchase_needs_its_own_switch_even_for_invited_buyers(): void
    {
        $this->ready();
        foreach (config('pricing.prices') as $i => $price) {
            config(["pricing.prices.{$i}.stripe_price_id" => 'price_'.$i]);
        }
        app()->forgetInstance(PricingCatalog::class);
        $resolve = fn (string $country, string $currency) => app(CheckoutOfferResolver::class)->resolve(
            PriceSelection::fromInput('wordpress', 'basic', 'monthly'), $country, 'pilot@example.com', $currency, null, null);
        $this->assertSame('HUF', $resolve('HU', 'HUF')['price']->money->currency->code);
        try {
            $resolve('DE', 'EUR');
            $this->fail('A live foreign purchase must stay closed.');
        } catch (MarketNotAvailable) {
        }
        config(['marketing_release.production_foreign_sales_enabled' => true]);
        $this->assertSame('EUR', $resolve('DE', 'EUR')['price']->money->currency->code);
    }

    public function test_plan_buttons_lead_to_the_checkout_only_while_the_sale_is_open(): void
    {
        $this->ready();
        foreach (['/hu', '/hu/pricing'] as $page) {
            $this->get($page)->assertOk()->assertSee('/checkout?product=wordpress', false)->assertSee(__('pricing.account_note', [], 'hu'));
        }
        config(['marketing_release.production_public_checkout_enabled' => false]);
        foreach (['/hu', '/hu/pricing'] as $page) {
            $this->get($page)->assertOk()->assertDontSee('/checkout?product=', false)->assertDontSee(__('pricing.account_note', [], 'hu'));
        }
    }

    public function test_a_customer_can_reset_the_password_but_staff_and_closed_portals_cannot_use_the_customer_path(): void
    {
        $this->ready();
        Notification::fake();
        $user = User::factory()->create(['email' => 'buyer@example.com', 'role' => null, 'password' => Hash::make('Old-password-123')]);
        Customer::factory()->create(['user_id' => $user->id, 'email' => 'buyer@example.com']);
        $operator = User::factory()->create(['email' => 'operator@example.com', 'role' => User::ROLE_OPERATOR]);

        $this->post('/forgot-password', ['email' => $operator->email]);
        Notification::assertNothingSentTo($operator);
        $this->post('/forgot-password', ['email' => 'buyer@example.com']);
        Notification::assertSentTo($user, CustomerPasswordReset::class);

        $this->post('/reset-password', ['email' => 'buyer@example.com', 'token' => Password::createToken($user),
            'password' => 'New-password-12345', 'password_confirmation' => 'New-password-12345'])->assertRedirect(route('login'));
        $this->assertTrue(Hash::check('New-password-12345', $user->fresh()->password));

        config(['marketing_release.production_customer_portal_open' => false]);
        $this->post('/reset-password', ['email' => 'buyer@example.com', 'token' => Password::createToken($user),
            'password' => 'Other-password-12345', 'password_confirmation' => 'Other-password-12345']);
        $this->assertTrue(Hash::check('New-password-12345', $user->fresh()->password));
    }

    public function test_the_backup_scope_needs_an_explicit_approval_to_cover_every_website(): void
    {
        $this->ready(['backup.scheduler.all_websites' => false]);
        $gate = app(BackupSchedulerGate::class);
        $this->assertSame('website_ids_missing', $gate->denial());
        config(['backup.scheduler.all_websites' => true]);
        $this->assertNull($gate->denial());
        $this->assertNull($gate->websiteUuids());
    }

    public function test_the_owner_notice_names_the_amount_but_no_customer_data(): void
    {
        $customer = Customer::factory()->create(['email' => 'buyer@example.com']);
        $subscription = Subscription::factory()->for($customer)->create();
        $invoice = new BillingInvoice;
        $invoice->forceFill(['stripe_invoice_id' => 'in_synthetic', 'amount_paid' => 899000, 'currency' => 'HUF']);
        $html = (new OwnerPaymentReceived($subscription, $invoice))->render();
        $this->assertStringContainsString("8,990\u{A0}Ft", $html);
        $this->assertStringContainsString('in_synthetic', $html);
        $this->assertStringNotContainsString('buyer@example.com', $html);
        $this->assertStringNotContainsString(e($customer->last_name), $html);
    }

    public function test_the_withdrawal_form_records_the_statement_and_sends_a_receipt_with_its_content(): void
    {
        $this->ready();
        Mail::fake();
        $owner = User::factory()->create(['email' => 'owner@example.com', 'role' => User::ROLE_OWNER, 'email_verified_at' => now()]);
        $this->withSession(['locale' => 'hu'])->get('/withdrawal')->assertOk()->assertSee('form id="withdrawal-form"', false);
        $this->post('/withdrawal', ['name' => ' Teszt  Elek ', 'email' => 'buyer@example.com', 'contract_reference' => 'WordPress Basic [x](https://evil.example)'])
            ->assertRedirect(route('withdrawal.create'))->assertSessionHas('withdrawal_received');
        $statement = WithdrawalStatement::sole();
        $this->assertSame('Teszt Elek', $statement->name);
        $this->assertNull($statement->customer_id);
        Mail::assertQueued(WithdrawalReceipt::class, fn ($mail) => $mail->hasTo('buyer@example.com'));
        Mail::assertQueued(WithdrawalReceivedOwner::class, fn ($mail) => $mail->hasTo($owner->email));
        $html = (new WithdrawalReceipt(new Collection([$statement])))->render();
        $this->assertStringContainsString('Teszt Elek', $html);
        $this->assertStringContainsString($statement->receivedAtLabel(), $html);
        $this->assertStringNotContainsString('evil.example', $html, 'A mail program must not turn a typed address into a link.');
        $this->post('/withdrawal', ['name' => ['a'], 'email' => 'x', 'contract_reference' => ''])->assertSessionHasErrors(['name', 'email', 'contract_reference']);
        $this->assertSame(1, WithdrawalStatement::count());
    }

    public function test_the_withdrawal_form_stores_every_statement_but_cannot_flood_an_address_or_the_owner(): void
    {
        $this->ready();
        Mail::fake();
        User::factory()->create(['email' => 'owner@example.com', 'role' => User::ROLE_OWNER, 'email_verified_at' => now()]);
        $send = fn (string $email, string $ip) => $this->withServerVariables(['REMOTE_ADDR' => $ip])
            ->post('/withdrawal', ['name' => 'Teszt', 'email' => $email, 'contract_reference' => 'x']);
        foreach (range(1, 5) as $i) {
            $send($i % 2 ? 'Buyer@example.com' : 'buyer@example.com', '192.0.2.'.$i)->assertSessionHas('withdrawal_received');
        }
        Mail::assertQueued(WithdrawalReceipt::class, 3);
        foreach (range(6, 40) as $i) {
            $send("b{$i}@example.com", '192.0.2.'.$i)->assertSessionHas('withdrawal_received');
        }
        $this->assertSame(40, WithdrawalStatement::count());
        Mail::assertQueued(WithdrawalReceipt::class, 30);
        Mail::assertQueued(WithdrawalReceivedOwner::class, 30);
        // Over the limit means later, not never.
        $state = fn () => collect(app(SystemStatus::class)->checks())->firstWhere('key', 'public_purchase')->status;
        $this->travel(61)->minutes();
        $this->assertSame(HealthStatus::Attention, $state());
        $this->artisan('withdrawals:send-pending')->assertSuccessful();
        // One Owner mail with all ten waiting statements; one receipt per waiting address, but not for the one at its daily limit.
        Mail::assertQueued(WithdrawalReceivedOwner::class, 31);
        Mail::assertQueued(WithdrawalReceivedOwner::class, fn ($mail) => $mail->statements->count() === 10);
        Mail::assertQueued(WithdrawalReceipt::class, 38);
        $this->travel(24)->hours();
        $this->artisan('withdrawals:send-pending')->assertSuccessful();
        Mail::assertQueued(WithdrawalReceipt::class, 39);
        Mail::assertQueued(WithdrawalReceipt::class, fn ($mail) => $mail->statements->count() === 2 && substr_count($mail->render(), 'Teszt') === 2);
        $this->assertSame(0, WithdrawalStatement::query()->mailPending()->count());
        $this->assertSame(HealthStatus::Healthy, $state());
        // One IPv6 network is one sender.
        foreach (range(1, 6) as $i) {
            $last = $send("c{$i}@example.com", '2001:db8:1:2::'.$i);
        }
        $last->assertStatus(429);
    }

    public function test_a_contract_can_be_terminated_without_signing_in_and_the_sender_keeps_the_whole_statement(): void
    {
        $this->ready();
        Mail::fake();
        $owner = User::factory()->create(['email' => 'owner@example.com', 'role' => User::ROLE_OWNER, 'email_verified_at' => now()]);
        $this->withSession(['locale' => 'en'])->get('/termination')->assertOk()->assertSee('form id="termination-form"', false)->assertSee('Cancel now');
        $this->get('/en')->assertSee('Cancel contracts here');
        $this->post('/termination', ['name' => 'Erika Muster', 'email' => 'buyer@example.com', 'contract_reference' => 'WordPress Basic, my.example',
            'type' => 'for_cause', 'reason' => 'No backups [x](https://evil.example)'])->assertRedirect(route('termination.create'));
        $statement = WithdrawalStatement::sole();
        $this->assertTrue($statement->isTermination());
        $this->get('/termination')->assertOk()->assertSee('Erika Muster')->assertSee('WordPress Basic, my.example')->assertSee('No backups')
            ->assertSee(__('termination.ends_at_once'))->assertSee($statement->receivedAtLabel())->assertDontSee('termination-form"', false);
        $this->get('/termination')->assertSee('Erika Muster');
        $this->followingRedirects()->from('/termination')->post('/termination', ['name' => 'Second Contract'])->assertSee('form id="termination-form"', false)->assertSee('Second Contract')->assertDontSee('Erika Muster');
        $this->assertSame(1, WithdrawalStatement::count());
        $this->get('/termination?new=1')->assertSee('form id="termination-form"', false)->assertDontSee('Erika Muster');
        $this->withSession(['termination_received' => $statement->uuid])->travel(16)->minutes();
        $this->get('/termination')->assertSee('form id="termination-form"', false)->assertDontSee('Erika Muster');
        $this->assertStringContainsString(__('emails.termination_received_owner.not_matched', locale: 'en'), (new WithdrawalReceivedOwner(new Collection([$statement])))->render());
        Mail::assertQueued(WithdrawalReceipt::class, fn ($mail) => $mail->hasTo('buyer@example.com') && $mail->envelope()->subject === 'We received your cancellation');
        Mail::assertQueued(WithdrawalReceivedOwner::class, fn ($mail) => $mail->hasTo($owner->email) && str_contains($mail->envelope()->subject, 'before the next charge'));
        $html = (new WithdrawalReceipt(new Collection([$statement])))->render();
        foreach (['Erika Muster', 'No backups', $statement->receivedAtLabel(), __('termination.ends_at_once')] as $expected) {
            $this->assertStringContainsString($expected, $html);
        }
        $this->assertStringNotContainsString('evil.example', $html, 'A mail program must not turn a typed address into a link.');
    }

    public function test_the_termination_form_asks_only_for_what_it_needs_and_refuses_a_past_day(): void
    {
        $this->ready();
        Mail::fake();
        $valid = ['name' => 'Teszt', 'email' => 'buyer@example.com', 'contract_reference' => 'x', 'type' => 'ordinary'];
        $this->post('/termination', [])->assertSessionHasErrors(['name', 'email', 'contract_reference', 'type']);
        $this->post('/termination', ['type' => 'other', 'end_on' => now()->subDays(2)->toDateString(), 'reason' => ['a']] + $valid)->assertSessionHasErrors(['type', 'end_on', 'reason']);
        $this->post('/termination', ['end_on' => 'tomorrow'] + $valid)->assertSessionHasErrors('end_on');
        $this->assertSame(0, WithdrawalStatement::count());
        $this->post('/termination', ['end_on' => '', 'reason' => ''] + $valid)->assertSessionHasNoErrors();
        $this->assertNull(WithdrawalStatement::sole()->requested_end_on);
    }

    public function test_the_end_of_the_paid_period_is_told_only_by_mail_and_only_when_it_is_certain(): void
    {
        $this->ready();
        Mail::fake();
        $this->travelTo('2027-01-10 12:00:00');
        $customer = Customer::factory()->create(['email' => 'buyer@example.com']);
        $subscription = fn () => Subscription::factory()->for($customer)->create(['status' => SubscriptionStatus::Active, 'current_period_end' => '2027-02-02 12:00:00']);
        $subscription();
        $send = function (array $fields = []): WithdrawalStatement {
            $this->withSession(['locale' => 'en'])->post('/termination', $fields + ['name' => 'Teszt', 'email' => 'buyer@example.com', 'contract_reference' => 'x', 'type' => 'ordinary'])->assertSessionHasNoErrors();

            return WithdrawalStatement::query()->latest('id')->first();
        };
        $statement = $send();
        $this->get('/termination')->assertDontSee('2027-02-02')->assertSee(__('termination.ends_period'));
        $this->assertSame('2027-02-02', $statement->endLabel());
        $this->assertStringContainsString('2027-02-02', (new WithdrawalReceipt(new Collection([$statement])))->render());
        $this->assertSame('2027-02-02', $send(['end_on' => '2027-01-20'])->endLabel());
        $this->assertSame(__('termination.ends_period_after', ['date' => '2027-03-20']), $send(['end_on' => '2027-03-20'])->endLabel());
        $this->assertSame('2027-01-20', $send(['type' => 'for_cause', 'end_on' => '2027-01-20'])->endLabel());
        $this->assertSame(SubscriptionStatus::Active, Subscription::sole()->status);
        $this->assertFalse(Subscription::sole()->cancel_at_period_end, 'An unproven sender must not end a subscription.');
        $this->travel(2)->minutes();
        Subscription::sole()->forceFill(['status' => SubscriptionStatus::PastDue, 'grace_ends_at' => now()->addDays(5)])->save();
        $this->assertSame(__('termination.ends_period'), $send()->endLabel(), 'The period after a failed renewal is not paid.');
        Subscription::sole()->forceFill(['status' => SubscriptionStatus::Active])->save();
        $subscription();
        $this->assertSame(__('termination.ends_period'), $send()->endLabel());
    }

    public function test_withdrawals_and_terminations_never_share_a_mail_or_an_allowance(): void
    {
        Mail::fake();
        User::factory()->create(['email' => 'owner@example.com', 'role' => User::ROLE_OWNER, 'email_verified_at' => now()]);
        foreach (['withdrawal', 'withdrawal', 'termination', 'termination'] as $kind) {
            WithdrawalStatement::create(['kind' => $kind, 'name' => 'Teszt', 'email' => 'buyer@example.com', 'contract_reference' => 'x', 'locale' => 'hu', 'received_at' => now()]);
        }
        $this->artisan('withdrawals:send-pending')->assertSuccessful();
        foreach ([WithdrawalReceipt::class, WithdrawalReceivedOwner::class] as $mail) {
            Mail::assertQueued($mail, 2);
            Mail::assertQueued($mail, fn ($queued) => $queued->statements->count() === 2 && $queued->statements->pluck('kind')->unique()->count() === 1);
        }
        // Three withdrawals today use up that form's receipts for the address, not the other form's.
        $this->ready();
        foreach (['withdrawal', 'withdrawal', 'withdrawal', 'termination'] as $form) {
            $this->post('/'.$form, ['name' => 'Teszt', 'email' => 'buyer@example.com', 'contract_reference' => 'x', 'type' => 'ordinary'])->assertSessionHasNoErrors();
        }
        $this->assertNotNull(WithdrawalStatement::query()->latest('id')->first()->receipt_queued_at);
        $this->assertSame(1, WithdrawalStatement::query()->whereNull('receipt_queued_at')->count());
    }

    public function test_waiting_receipts_are_never_combined_across_lookalike_addresses(): void
    {
        // MySQL's default collation takes the accented and the plain address for equal; SQLite does not, CI runs both.
        Mail::fake();
        $emails = ["victim@ex\u{e1}mple.com", 'victim@example.com', 'Victim@example.com', "v\u{ed}ctim@example.com"];
        foreach ($emails as $email) {
            WithdrawalStatement::create(['name' => 'Teszt', 'email' => $email, 'contract_reference' => 'x', 'locale' => 'hu', 'received_at' => now()]);
        }
        $this->artisan('withdrawals:send-pending')->assertSuccessful();
        Mail::assertQueued(WithdrawalReceipt::class, 3);
        foreach ([$emails[0] => 1, $emails[1] => 2, $emails[3] => 1] as $email => $count) {
            Mail::assertQueued(WithdrawalReceipt::class, fn ($mail) => $mail->to[0]['address'] === $email && $mail->statements->count() === $count
                && $mail->statements->every(fn ($statement) => strtolower($statement->email) === $email));
        }
        $this->expectException(\LogicException::class);
        (new \ReflectionMethod(WithdrawalMails::class, 'receipt'))->invoke(app(WithdrawalMails::class),
            WithdrawalStatement::query()->whereIn('email', [$emails[0], $emails[1]])->get());
    }

    public function test_new_statements_cannot_keep_waiting_mails_waiting(): void
    {
        Mail::fake();
        User::factory()->create(['email' => 'owner@example.com', 'role' => User::ROLE_OWNER, 'email_verified_at' => now()]);
        // The whole hourly allowance is used up by new statements, and one more waits.
        foreach (range(1, 31) as $i) {
            app(WithdrawalMails::class)->send(WithdrawalStatement::create(['name' => 'Teszt', 'email' => "b{$i}@example.com",
                'contract_reference' => 'x', 'locale' => 'hu', 'received_at' => now()]));
        }
        $this->assertSame(1, WithdrawalStatement::query()->mailPending()->count());
        $this->artisan('withdrawals:send-pending')->assertSuccessful();
        $this->assertSame(0, WithdrawalStatement::query()->mailPending()->count());
        Mail::assertQueued(WithdrawalReceipt::class, 31);
        Mail::assertQueued(WithdrawalReceivedOwner::class, 31);
    }

    public function test_plus_variants_of_one_mailbox_share_the_daily_receipts(): void
    {
        $this->ready();
        Mail::fake();
        $statement = fn (string $email, ?int $customer = null) => WithdrawalStatement::query()->forceCreate(['name' => 'Teszt', 'email' => $email,
            'customer_id' => $customer, 'contract_reference' => 'x', 'locale' => 'hu', 'received_at' => now()]);
        foreach (['a+1@example.com', 'A+2@example.com', 'a+3@example.com', 'a+4@example.com', 'a+5@example.com'] as $email) {
            $statement($email);
        }
        // Filed last, but made-up variants cannot hold back a plain address or a known customer.
        $statement('a@example.com');
        $statement('a+shop@example.com', Customer::factory()->create(['email' => 'a+shop@example.com'])->id);

        $this->artisan('withdrawals:send-pending')->assertSuccessful();

        $this->assertSame(['a+4@example.com', 'a+5@example.com'], WithdrawalStatement::query()->whereNull('receipt_queued_at')->orderBy('id')->pluck('email')->all());
    }

    public function test_a_lookalike_login_is_never_linked_to_a_new_customer(): void
    {
        $lookalike = User::factory()->create(['email' => "buyer@ex\u{e1}mple.com"]);
        $customer = app(ProvisionCustomer::class)->forIntent($this->unpaidIntent(), null);
        $this->assertNotSame($lookalike->id, $customer->user_id);
    }

    public function test_a_paid_order_is_never_attached_to_a_lookalike_customer(): void
    {
        $intent = $this->unpaidIntent();
        $lookalike = Customer::factory()->create(['email' => "buyer@ex\u{e1}mple.com"]);
        // Only MySQL takes the two addresses for equal.
        if (Customer::findByEmail('buyer@example.com')?->is($lookalike)) {
            $this->expectException(\UnexpectedValueException::class);
        }
        $this->assertFalse(app(ProvisionCustomer::class)->forIntent($intent, null)->is($lookalike));
    }

    public function test_a_lookalike_address_is_never_taken_for_an_existing_customer(): void
    {
        $this->ready();
        Mail::fake();
        $this->order(['email' => "buyer@ex\u{e1}mple.com", 'early_start' => '1'])->assertSessionHasErrors(['email' => __('checkout.errors.email_ascii')]);
        $this->assertSame(0, CheckoutIntent::count());

        $accented = Customer::factory()->create(['email' => "buyer@ex\u{e1}mple.com"]);
        $plain = Customer::factory()->create(['email' => 'other@example.com']);
        foreach (['buyer@example.com' => null, "\u{f3}ther@example.com" => null, 'Other@Example.com' => $plain->id] as $email => $customerId) {
            $this->post('/withdrawal', ['name' => 'Teszt', 'email' => $email, 'contract_reference' => 'x'])->assertSessionHas('withdrawal_received');
            $this->assertSame($customerId, WithdrawalStatement::query()->latest('id')->first()->customer_id);
        }

        // MySQL finds the accented customer for the plain address, so the order is refused before payment; SQLite tells them apart.
        $response = $this->order(['early_start' => '1']);
        if (Customer::findByEmail('buyer@example.com')?->is($accented)) {
            $response->assertSessionHasErrors(['email' => __('checkout.errors.existing_customer_login_required')]);
            $this->assertSame(0, CheckoutIntent::count());
        } else {
            $response->assertStatus(303);
        }
    }

    public function test_the_owner_sees_every_withdrawal_statement_with_its_deadline(): void
    {
        $owner = User::factory()->owner()->create();
        $this->get('/owner/withdrawals')->assertRedirect();
        $this->actingAs($owner, 'owner')->get('/owner/withdrawals')->assertOk()->assertSee(__('owner.withdrawals.empty'));
        $customer = Customer::factory()->create(['email' => 'buyer@example.com']);
        // 23:30 UTC is already the next day in Budapest; the deadline counts from that day.
        WithdrawalStatement::create(['name' => '<b>Teszt</b>', 'email' => 'buyer@example.com', 'contract_reference' => 'WordPress Basic', 'locale' => 'hu',
            'customer_id' => $customer->id, 'received_at' => '2027-01-05 23:30:00']);
        $this->get('/owner/withdrawals')->assertOk()->assertSee('<b>Teszt</b>')->assertDontSee('<b>Teszt</b>', false)
            ->assertSee('2027-01-06 00:30')->assertSee('2027-01-20')->assertSee(route('owner.customers.show', $customer), false)
            ->assertSee(__('owner.withdrawals.receipt_waiting'));
        WithdrawalStatement::create(['kind' => 'termination', 'name' => 'Erika', 'email' => 'e@example.com', 'contract_reference' => 'x', 'for_cause' => true, 'reason' => '<i>why</i>',
            'requested_end_on' => '2027-03-01', 'locale' => 'en', 'received_at' => '2027-01-05 10:00:00']);
        $this->get('/owner/withdrawals')->assertSee(__('owner.withdrawals.kind_termination'))->assertSee('<i>why</i>')->assertSee('2027-03-01')->assertDontSee('2027-01-19');
    }

    public function test_a_payment_is_recorded_when_the_address_became_a_staff_login_after_the_order(): void
    {
        $this->ready();
        $this->order(['early_start' => '1'])->assertStatus(303);
        User::factory()->create(['email' => 'buyer@example.com', 'role' => User::ROLE_OPERATOR, 'email_verified_at' => now()]);
        $customer = app(ProvisionCustomer::class)->forIntent(CheckoutIntent::sole(), 'cus_synthetic');
        $this->assertNull($customer->fresh()->user_id);
        $this->assertDatabaseHas('admin_audit_events', ['event' => 'customer.login_not_linked', 'subject_key' => $customer->uuid]);
    }

    public function test_the_withdrawal_form_follows_the_portal_and_outlives_a_paused_sale(): void
    {
        $this->ready(['marketing_release.production_public_checkout_enabled' => false]);
        foreach (['withdrawal', 'termination'] as $form) {
            foreach (['GET', 'POST'] as $method) {
                $this->assertTrue($this->allows($method, '/'.$form));
            }
            $this->assertFalse($this->allows('GET', "/{$form}/x"));
            $this->get('/hu')->assertSee('href="'.route($form.'.create').'"', false);
        }
        config(['marketing_release.production_customer_portal_open' => false]);
        foreach (['withdrawal', 'termination'] as $form) {
            $this->assertFalse($this->allows('GET', '/'.$form));
            $this->get('/hu')->assertDontSee('href="'.route($form.'.create').'"', false);
        }
    }

    /** @param array<string, mixed> $overrides */
    private function order(array $overrides = [])
    {
        foreach (config('pricing.prices') as $i => $price) {
            config(["pricing.prices.{$i}.stripe_price_id" => 'price_'.$i]);
        }
        app()->forgetInstance(PricingCatalog::class);
        $this->app->instance(CheckoutGateway::class, new FakeCheckoutGateway);
        [$terms, $dpa] = array_map(fn (string $type) => LegalDocumentVersion::query()->where('document_type', $type)->where('locale', app()->getLocale())->sole(), ['terms_of_service', 'dpa']);

        return $this->from('/checkout')->post('/checkout', $overrides + ['product' => 'wordpress', 'plan' => 'basic', 'interval' => 'monthly', 'currency' => 'HUF',
            'email' => 'buyer@example.com', 'first_name' => 'Teszt', 'last_name' => 'Elek', 'customer_type' => 'individual', 'country' => 'HU',
            'address_line1' => 'Fő utca 1.', 'postal_code' => '1011', 'city' => 'Budapest',
            'terms_document_uuid' => $terms->uuid, 'terms_content_sha256' => $terms->content_sha256, 'terms_accepted' => '1',
            'dpa_document_uuid' => $dpa->uuid, 'dpa_content_sha256' => $dpa->content_sha256]);
    }

    public function test_a_private_buyer_must_ask_for_the_early_start_and_a_company_need_not(): void
    {
        $this->ready();
        $this->order()->assertSessionHasErrors('early_start');
        $this->assertSame(0, CheckoutIntent::count());
        $this->order(['early_start' => '1'])->assertStatus(303);
        $this->assertNotNull(CheckoutIntent::sole()->early_start_requested_at);
        $this->order(['email' => 'firm@example.com', 'customer_type' => 'company', 'company_name' => 'Synthetic Kft.', 'early_start' => '1'])->assertStatus(303);
        $this->assertNull(CheckoutIntent::query()->where('email', 'firm@example.com')->sole()->early_start_requested_at);
    }

    public function test_a_company_from_abroad_orders_on_production_only_with_the_foreign_switch(): void
    {
        $this->app->instance(VatNumberProvider::class, new class implements VatNumberProvider
        {
            public function validate(string $countryCode, string $number): VatProviderResult
            {
                return new VatProviderResult(true, null, null, 'Beispiel GmbH', null);
            }
        });
        $order = fn () => $this->order(['email' => 'firma@example.com', 'customer_type' => 'company', 'company_name' => 'Beispiel GmbH', 'country' => 'DE', 'currency' => 'EUR',
            'tax_id' => 'DE123456789', 'business_purpose' => '1']);
        $this->ready();
        $order()->assertSessionHasErrors('country');
        $this->get('/checkout?product=wordpress&plan=basic&interval=monthly')->assertOk()->assertDontSee(__('checkout.fields.business_tax_id_hint'));
        $this->assertSame(0, CheckoutIntent::count());
        config(['marketing_release.production_foreign_sales_enabled' => true]);
        $order()->assertStatus(303);
        $this->assertNotNull(CheckoutIntent::sole()->vat_validation_id);
    }

    public function test_one_tick_accepts_the_exact_terms_and_data_processing_agreement(): void
    {
        $this->ready();
        Mail::fake();
        $this->order(['early_start' => '1', 'terms_accepted' => '0'])->assertSessionHasErrors('terms_accepted');
        $this->order(['early_start' => '1', 'dpa_document_uuid' => null])->assertSessionHasErrors('dpa_document_uuid');
        $this->order(['early_start' => '1', 'dpa_content_sha256' => str_repeat('a', 64)])->assertSessionHasErrors('dpa_content_sha256');
        $this->assertSame(0, CheckoutIntent::count());

        $this->order(['early_start' => '1'])->assertStatus(303);
        $intent = CheckoutIntent::sole();
        $this->assertSame(hash('sha256', 'dpa'.app()->getLocale()), $intent->dpa_document_sha256);
        $customer = app(ProvisionCustomer::class)->forIntent($intent, 'cus_synthetic');
        app(ProvisionCustomer::class)->forIntent($intent->fresh(), 'cus_synthetic');
        $this->assertEqualsCanonicalizing(['terms_of_service', 'dpa'], LegalDocumentAcceptance::query()->where('user_id', $customer->fresh()->user_id)->pluck('document_type')->all());
    }

    public function test_the_checkout_page_names_both_documents_and_the_unusual_terms(): void
    {
        $this->ready();
        $this->order(['early_start' => '1']);
        $this->withoutVite()->get(route('checkout.show', ['product' => 'wordpress', 'plan' => 'basic', 'interval' => 'monthly']))->assertOk()
            ->assertSee(route('legal.terms'), false)->assertSee(route('legal.dpa'), false)->assertSee('name="dpa_document_uuid"', false)
            ->assertSee(__('checkout.legal.points.renewal'))->assertSee(__('checkout.legal.points.transfer'))->assertSee(__('checkout.legal.points.liability'))
            ->assertDontSee(__('checkout.legal.points.foreign'))->assertDontSee(__('checkout.tax_note_foreign'));
        config(['marketing_release.production_foreign_sales_enabled' => true]);
        $this->get(route('checkout.show', ['product' => 'wordpress', 'plan' => 'basic', 'interval' => 'monthly']))->assertOk()
            ->assertSee(__('checkout.legal.points.foreign'))->assertSee(__('checkout.tax_note_foreign'));
    }

    public function test_a_tick_is_kept_only_for_the_texts_it_was_given_for(): void
    {
        $this->ready();
        $page = route('checkout.show', ['product' => 'wordpress', 'plan' => 'basic', 'interval' => 'monthly']);
        $ticked = '/name="terms_accepted" value="1" required\s+checked/';
        $this->order([])->assertSessionHasErrors('early_start');
        $this->assertMatchesRegularExpression($ticked, $this->withoutVite()->get($page)->assertOk()->assertDontSee(__('checkout.legal.changed'))->getContent());
        $this->order(['early_start' => '1', 'dpa_document_uuid' => (string) Str::uuid()])->assertRedirect();
        $this->assertDoesNotMatchRegularExpression($ticked, $this->get($page)->assertOk()->assertSee(__('checkout.legal.changed'))->getContent());
    }

    public function test_the_order_confirmation_carries_the_order_and_the_full_accepted_texts(): void
    {
        $this->ready();
        LegalDocumentVersion::query()->where('document_type', 'dpa')->get()->each(fn ($document) => $document->forceFill([
            'body' => '<h2>Tárgy</h2><table><tr><td>Hetzner</td></tr></table><p><a href="/terms">x</a></p><p><a href="mailto:help@example.com">Írjon</a> <a href="mailto:own@example.com">own@example.com</a></p>'])->saveQuietly());
        $this->order(['early_start' => '1', 'first_name' => '<b>Teszt</b>'])->assertStatus(303);
        $intent = CheckoutIntent::sole();
        foreach (['hu', 'en'] as $locale) {
            $intent->forceFill(['locale' => $locale])->save();
            $mail = new OrderConfirmation($intent->fresh());
            $mail->assertHasSubject(trans('emails.order_confirmation.subject', [], $locale));
            $html = $mail->render();
            foreach ([$intent->uuid, 'Synthetic terms_of_service', '<h2>Tárgy</h2>', '<td>Hetzner</td>', 'href="'.config('app.url').'/terms"', '&lt;b&gt;Teszt&lt;/b&gt;',
                e(trans('checkout.legal.early_start', [], $locale)), route('withdrawal.create'), trans('pricing.units.monthly', [], $locale)] as $expected) {
                $this->assertStringContainsString($expected, $html);
            }
            $mail->assertSeeInText('Hetzner');
            $mail->assertSeeInText('x ('.config('app.url').'/terms)');
            $mail->assertSeeInText('Írjon (help@example.com) own@example.com');
            $mail->assertDontSeeInText('<td>');
        }
        // Stripe may activate the subscription before it reports the checkout as completed: the date is there all the same.
        $this->assertNull($intent->completed_at);
        $this->assertStringContainsString('2026-12-24 11:30 (Europe/Budapest)', (new OrderConfirmation($intent->fresh(), Carbon::parse('2026-12-24 10:30:00', 'UTC')))->render());
        config(['marketing_release.production_customer_portal_open' => false]);
        $closed = new OrderConfirmation($intent->fresh());
        $closed->assertSeeInText(trans('emails.order_confirmation.withdrawal_reply', [], 'en'));
        $this->assertStringNotContainsString(route('withdrawal.create'), $closed->render(), 'No link to a form that is not open.');
        config(['marketing_release.production_customer_portal_open' => true]);
        $intent->forceFill(['customer_type' => 'company', 'early_start_requested_at' => null])->save();
        $company = (new OrderConfirmation($intent->fresh()))->render();
        $this->assertStringNotContainsString(route('withdrawal.create'), $company);
    }

    public function test_an_unsent_order_confirmation_is_shown_to_the_owner_and_can_be_sent_again(): void
    {
        $customer = Customer::factory()->create();
        $row = BillingEmailOutbox::create(['event_key' => 'a', 'customer_id' => $customer->id, 'notification' => 'order_confirmation', 'locale' => 'hu', 'status' => 'delivery_unknown', 'attempts' => 1]);
        $other = BillingEmailOutbox::create(['event_key' => 'b', 'customer_id' => $customer->id, 'notification' => 'payment_received', 'locale' => 'hu', 'status' => 'delivery_unknown', 'attempts' => 1]);
        $check = fn () => collect(app(SystemStatus::class)->checks())->firstWhere('key', 'public_purchase');
        $this->assertSame(HealthStatus::Attention, $check()->status);
        Queue::fake();
        $this->artisan('billing:emails:drain')->assertSuccessful();
        Queue::assertNothingPushed();
        $this->artisan('billing:emails:drain --retry-order-confirmations')->assertSuccessful();
        Queue::assertPushed(ProcessBillingEmailOutboxJob::class, 1);
        $this->assertSame(['pending', 'delivery_unknown'], [$row->fresh()->status, $other->fresh()->status]);
        $this->assertSame(HealthStatus::Healthy, $check()->status);
    }

    public function test_nobody_can_turn_a_staff_login_into_a_customer_by_buying_with_its_address(): void
    {
        $this->ready();
        User::factory()->create(['email' => 'owner@example.com', 'role' => User::ROLE_OWNER, 'email_verified_at' => now()]);
        $this->order(['email' => 'Owner@example.com', 'early_start' => '1'])->assertSessionHasErrors('email');
        $this->assertSame(0, CheckoutIntent::count());
    }

    public function test_a_known_foreign_customer_cannot_declare_hungary(): void
    {
        $this->ready();
        $customer = Customer::factory()->create(['country_code' => 'DE']);
        $this->expectException(MarketNotAvailable::class);
        app(CheckoutOfferResolver::class)->resolve(PriceSelection::fromInput('wordpress', 'basic', 'monthly'), 'HU', $customer->email, 'HUF', null, $customer);
    }

    public function test_an_activation_link_never_works_for_staff_or_an_already_active_login(): void
    {
        $this->ready();
        $active = User::factory()->create(['email' => 'buyer@example.com', 'role' => null, 'email_verified_at' => now(), 'password' => Hash::make('Old-password-123')]);
        Customer::factory()->create(['user_id' => $active->id, 'email' => $active->email]);
        $owner = User::factory()->create(['email' => 'owner@example.com', 'role' => User::ROLE_OWNER, 'email_verified_at' => null, 'password' => Hash::make('Old-password-123')]);
        foreach ([$active, $owner] as $user) {
            $this->post('/account/activate', ['email' => $user->email, 'token' => Password::createToken($user),
                'password' => 'New-password-12345', 'password_confirmation' => 'New-password-12345'])->assertRedirect(route('password.request'));
            $this->assertTrue(Hash::check('Old-password-123', $user->fresh()->password));
        }
        $this->assertGuest();
    }

    public function test_the_subscription_page_shows_only_the_buttons_the_gate_lets_through(): void
    {
        $this->ready();
        $user = User::factory()->create(['role' => null, 'email_verified_at' => now()]);
        $customer = Customer::factory()->create(['user_id' => $user->id, 'email' => $user->email]);
        $subscription = Subscription::factory()->for($customer)->create(['billing_source' => 'stripe', 'cancel_at_period_end' => false]);
        $this->actingAs($user)->get(route('account.subscription'))->assertOk()
            ->assertSee(route('account.subscriptions.cancel', $subscription), false)
            ->assertDontSee(route('account.subscriptions.change', $subscription), false);
        config(['marketing_release.production_customer_portal_open' => false, 'marketing_release.production_pilot_emails' => [$user->email]]);
        $this->actingAs($user)->get(route('account.subscription'))->assertOk()
            ->assertDontSee(route('account.subscriptions.cancel', $subscription), false);
    }

    public function test_the_owner_keeps_the_way_back_to_the_owner_login_after_asking_for_a_link(): void
    {
        $this->ready();
        $this->from('/owner/login')->get('/forgot-password')->assertSee(route('owner.login'), false);
        $this->from('/forgot-password')->post('/forgot-password', ['email' => 'nobody@example.com']);
        $this->from('/forgot-password')->get('/forgot-password')->assertSee(route('owner.login'), false);
        $this->flushSession();
        $this->from('/login')->get('/forgot-password')->assertDontSee(route('owner.login'), false);
    }

    private function unpaidIntent(): CheckoutIntent
    {
        return CheckoutIntent::query()->forceCreate(['status' => 'checkout_created', 'email' => 'buyer@example.com', 'first_name' => 'Teszt', 'last_name' => 'Elek', 'country' => 'HU',
            'product_type' => 'wordpress', 'plan' => 'basic', 'interval' => 'monthly', 'market' => 'HU', 'currency' => 'HUF', 'amount' => 899000,
            'tax_treatment' => 'final_price_no_vat_added', 'stripe_price_id' => 'price_x']);
    }

    public function test_the_homepage_texts_about_ordering_follow_the_sale(): void
    {
        $texts = function (string $locale): array {
            $open = (array) __('home.purchase_open', [], $locale);

            return [[...array_column($open['steps'], 'text'), ...array_values($open['faq']), $open['cta_text']], [
                ...array_column((array) __('home.how.steps', [], $locale), 'text'), __('home.cta.text', [], $locale),
                ...array_map(fn (string $key) => __("home.faq.items.{$key}.answer", [], $locale), array_keys($open['faq'])),
            ]];
        };

        $this->ready(['marketing_release.production_public_checkout_enabled' => false]);
        foreach (['hu', 'en'] as $locale) {
            [$open, $closed] = $texts($locale);
            $page = $this->get("/{$locale}/")->assertOk();
            array_map(fn (string $text) => $page->assertSee($text), $closed);
            array_map(fn (string $text) => $page->assertDontSee($text), $open);
        }

        // The English page shows a foreign currency here, so it follows only when foreign sales are open too.
        config(['marketing_release.production_public_checkout_enabled' => true, 'marketing_release.production_foreign_sales_enabled' => true]);
        $this->assertSame([], app(PublicPurchase::class)->problems());
        foreach (['hu', 'en'] as $locale) {
            [$open, $closed] = $texts($locale);
            $page = $this->get("/{$locale}/")->assertOk();
            array_map(fn (string $text) => $page->assertSee($text), $open);
            array_map(fn (string $text) => $page->assertDontSee($text), $closed);
        }

        // The texts ask about the sale once per page, the pricing table once more: 8 legal documents each.
        $queries = 0;
        DB::listen(function ($query) use (&$queries) {
            $queries += (int) str_contains($query->sql, 'legal_document_versions');
        });
        $this->get('/hu/')->assertOk();
        $this->assertLessThanOrEqual(24, $queries);

        // Requested, but a precondition is missing: the page keeps the closed texts.
        config(['mail.notices.owner_payment' => false]);
        $this->get('/hu/')->assertOk()->assertSee(__('home.faq.items.start.answer', [], 'hu'))->assertDontSee(__('home.purchase_open.faq.start', [], 'hu'));
    }

    public function test_the_texts_and_the_plan_buttons_agree_for_a_foreign_currency(): void
    {
        $this->ready();
        foreach (array_keys(config('pricing.prices')) as $i) {
            config(["pricing.prices.{$i}.stripe_price_id" => 'price_'.$i]);
        }
        app()->forgetInstance(PricingCatalog::class);
        $page = fn () => $this->withHeader('Accept-Language', 'de-DE,de;q=0.9')->get('/en/')->assertOk()->assertSee('€');

        $page()->assertSee(__('pricing.contact_for_plan', [], 'en'))->assertSee(__('home.faq.items.start.answer', [], 'en'))
            ->assertDontSee(__('home.purchase_open.faq.start', [], 'en'))->assertDontSee('/checkout?', false)->assertDontSee(__('pricing.foreign_note', [], 'en'));

        config(['marketing_release.production_foreign_sales_enabled' => true]);
        $page()->assertDontSee(__('pricing.contact_for_plan', [], 'en'))->assertDontSee(__('home.faq.items.start.answer', [], 'en'))
            ->assertSee(__('home.purchase_open.faq.start', [], 'en'))->assertSee('/checkout?', false)
            ->assertSee(__('pricing.foreign_note', [], 'en'));
        config(['foreign_sales.eu_private_buyers' => false]);
        $page()->assertSee(__('pricing.foreign_note_companies', [], 'en'))->assertDontSee(__('pricing.foreign_note', [], 'en'));
    }

    public function test_the_open_sale_texts_fit_the_owner_editor(): void
    {
        foreach (['hu', 'en'] as $locale) {
            $this->assertSame(['plan', 'agree', 'maintain'], array_keys((array) __('home.purchase_open.steps', [], $locale)));
            foreach ((array) __('home.purchase_open.steps', [], $locale) as $step) {
                $this->assertLessThanOrEqual(60, mb_strlen($step['title']));
                $this->assertLessThanOrEqual(160, mb_strlen($step['text']));
            }
            $this->assertSame([], array_diff_key((array) __('home.purchase_open.faq', [], $locale), (array) __('home.faq.items', [], $locale)));
        }
    }
}
