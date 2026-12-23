<?php

namespace Tests\Feature\Privacy;

use App\Billing\InternalPlan;
use App\Billing\InternalPlans;
use App\Billing\ProvisionCustomer;
use App\Billing\ReconcileStripeSubscriptions;
use App\Billing\StripeSubscriptionReader;
use App\Billing\SubscriptionStatus;
use App\Jobs\Monitoring\RunWebsiteProbe;
use App\Jobs\ProcessBillingEmailOutboxJob;
use App\Mail\OwnerPaymentReceived;
use App\Models\Backup;
use App\Models\BillingEmailOutbox;
use App\Models\BillingReconciliationMarker;
use App\Models\CheckoutIntent;
use App\Models\Connector;
use App\Models\Customer;
use App\Models\CustomerBillingIdentity;
use App\Models\MonitoringIncident;
use App\Models\RecoveryOffer;
use App\Models\StripeWebhookInbox;
use App\Models\Subscription;
use App\Models\User;
use App\Models\Website;
use App\Owner\SystemStatus;
use App\Pricing\ProductType;
use App\Privacy\AccountClosing;
use App\Privacy\PrivacyRequestSource;
use App\Privacy\PrivacyRequestType;
use Closure;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Mail;
use Illuminate\Support\Facades\Queue;
use Illuminate\Support\Str;
use Illuminate\Validation\ValidationException;
use PHPUnit\Framework\Attributes\DataProvider;
use Tests\Concerns\ActsAsOwner;
use Tests\Concerns\SendsStripeWebhooks;
use Tests\TestCase;
use UnexpectedValueException;

/** Accounts are closed and anonymised 90 days after the last contract, and the contract evidence stays (docs/DATA_RETENTION.md). */
class AccountClosingTest extends TestCase
{
    use ActsAsOwner, RefreshDatabase, SendsStripeWebhooks;

    protected function setUp(): void
    {
        parent::setUp();
        $this->freezeSecond();
        config(['privacy.account_closing.enabled' => true, 'platform.recovery_mode' => false]);
    }

    private function customer(?int $endedDaysAgo = 90, SubscriptionStatus $status = SubscriptionStatus::Canceled): Customer
    {
        $customer = Customer::factory()->withUser()->create(['first_name' => 'Anna', 'last_name' => 'Minta', 'stripe_customer_id' => 'cus_'.Str::random(10)]);
        $this->subscription($customer, $endedDaysAgo, $status);

        return $customer->refresh();
    }

    private function subscription(Customer $customer, ?int $endedDaysAgo, SubscriptionStatus $status = SubscriptionStatus::Canceled): Subscription
    {
        return Subscription::factory()->status($status)->create(['customer_id' => $customer->id, 'ended_at' => $endedDaysAgo === null ? null : now()->subDays($endedDaysAgo)]);
    }

    private function order(Customer $customer, int $daysAgo = 400): CheckoutIntent
    {
        $intent = CheckoutIntent::query()->forceCreate([
            'status' => 'completed', 'email' => $customer->email, 'first_name' => $customer->first_name, 'last_name' => $customer->last_name,
            'country' => 'HU', 'customer_type' => 'individual', 'billing_address' => ['line1' => 'Teszt utca 1.'], 'product_type' => 'wordpress', 'plan' => 'basic',
            'interval' => 'monthly', 'market' => 'hu', 'currency' => 'HUF', 'amount' => 899000, 'tax_treatment' => 'final_price_no_vat_added', 'stripe_price_id' => 'price_x', 'browser_session_hash' => str_repeat('a', 64), 'customer_id' => $customer->id, 'completed_at' => now()->subDays($daysAgo),
        ]);
        DB::table('checkout_intents')->where('id', $intent->id)->update(['created_at' => now()->subDays($daysAgo)]);

        return $intent->refresh();
    }

    private function run90(): void
    {
        $this->artisan('privacy:close-ended-accounts')->assertSuccessful();
    }

    public function test_the_account_is_anonymised_and_the_contract_evidence_stays(): void
    {
        $customer = $this->customer();
        $email = $customer->email;
        $stripe = $customer->stripe_customer_id;
        $order = $this->order($customer);
        $identity = CustomerBillingIdentity::query()->forceCreate(['customer_id' => $customer->id, 'version' => 1, 'source' => 'checkout', 'customer_type' => 'individual', 'legal_name' => 'Anna Minta', 'country_code' => 'HU', 'verification_status' => 'not_required']);
        $website = Website::factory()->create(['customer_id' => $customer->id, 'subscription_id' => $customer->subscriptions()->value('id'), 'url' => 'https://anna-minta.example']);
        $connector = Connector::query()->forceCreate(['uuid' => (string) Str::uuid(), 'installation_id' => (string) Str::uuid(), 'credential_hash' => str_repeat('a', 64), 'status' => Connector::ACTIVE, 'connector_version' => '0.4.16', 'credential_hint' => 'abcd', 'website_id' => $website->id, 'site_url' => 'https://anna-minta.example', 'admin_access_url' => 'https://anna-minta.example/wp-login.php']);
        $user = $customer->user;
        DB::table('sessions')->insert(['id' => 's', 'user_id' => $user->id, 'payload' => '', 'last_activity' => now()->getTimestamp()]);
        $other = $this->customer(10);
        $before = [$order->getAttributes(), $identity->refresh()->getAttributes(), $customer->subscriptions()->first()->getAttributes()];

        $this->artisan('privacy:close-ended-accounts --dry-run')->expectsOutputToContain($customer->uuid)->assertSuccessful();
        $this->assertSame($email, $customer->refresh()->email, 'A dry run changes nothing.');

        $this->run90();

        $customer->refresh();
        $this->assertTrue($customer->isAnonymized());
        $this->assertFalse($customer->active);
        $this->assertSame(['Deleted', 'Account', null, null], [$customer->first_name, $customer->last_name, $customer->billing_address, $customer->company_name]);
        $this->assertSame($stripe, $customer->stripe_customer_id);
        $this->assertSame($customer->email, $user->refresh()->email);
        $this->assertSame('Deleted Account', $user->name);
        $this->assertFalse(auth()->guard('web')->validate(['email' => $email, 'password' => 'password-123456']));
        $this->assertFalse(auth()->guard('web')->validate(['email' => $user->email, 'password' => 'password-123456']));
        $this->assertSame(0, DB::table('sessions')->count());
        $this->assertStringEndsWith('.privacy.invalid', $website->refresh()->url);
        $this->assertSame([$website->url, null, Connector::REVOKED], [$connector->refresh()->site_url, $connector->admin_access_url, $connector->status]);
        $this->assertSame($before, [$order->refresh()->getAttributes(), $identity->refresh()->getAttributes(), $customer->subscriptions()->first()->getAttributes()], 'evidence is untouched');
        $this->assertDatabaseHas('admin_audit_events', ['event' => 'privacy.account.closed', 'subject_key' => $customer->uuid]);

        // The same address can become a customer again, with a new account.
        $this->assertNull(Customer::findByEmail($email));
        $this->assertFalse(User::query()->where('email', $email)->exists());
        $this->assertFalse($other->refresh()->isAnonymized());

        $this->assertSame(0, app(AccountClosing::class)->due()->count(), 'once only');
        $this->run90();
        $this->assertDatabaseCount('admin_audit_events', 1);
    }

    public function test_only_customers_without_any_contract_for_90_days_are_due(): void
    {
        $due = $this->customer(90);
        $this->customer(89);
        $this->customer(null);
        foreach ([SubscriptionStatus::Active, SubscriptionStatus::PastDue, SubscriptionStatus::Unpaid, SubscriptionStatus::Paused, SubscriptionStatus::Pending] as $status) {
            $this->customer(200, $status);
        }
        $this->subscription($this->customer(300), 20);
        $this->subscription($this->customer(300), null, SubscriptionStatus::Active);
        Customer::factory()->create();
        foreach ([['paid', 20, null], ['completed', 200, 30]] as [$status, $paid, $completed]) {
            $this->offer($this->customer(300), $status, $paid, $completed);
        }
        $this->offer($longAgo = $this->customer(301), 'completed', 200, 100);

        $this->assertSame([$longAgo->id, $due->id], app(AccountClosing::class)->due()->pluck('id')->all());
    }

    private function offer(Customer $customer, string $status, ?int $paid, ?int $completed): void
    {
        RecoveryOffer::query()->forceCreate(['uuid' => (string) Str::uuid(), 'customer_id' => $customer->id, 'website_id' => Website::factory()->create(['customer_id' => $customer->id])->id,
            'title' => 'x', 'scope' => 'x', 'amount' => 100, 'currency' => 'HUF', 'valid_until' => now()->addDay(), 'status' => $status,
            'paid_at' => $paid === null ? null : now()->subDays($paid), 'completed_at' => $completed === null ? null : now()->subDays($completed)]);
    }

    /** @return array<string, array{string, Closure(self, Customer): mixed}> */
    public static function blockers(): array
    {
        $request = fn (PrivacyRequestType $type) => fn (self $t, Customer $c) => $c->privacyRequests()->forceCreate(['uuid' => (string) Str::uuid(), 'request_type' => $type, 'status' => 'requested',
            'active_request_key' => 'active', 'idempotency_hash' => hash('sha256', $type->value), 'source' => PrivacyRequestSource::cases()[0], 'requested_at' => now()]);

        return [
            'staff login' => ['staff_login', fn (self $t, Customer $c) => $c->user->forceFill(['role' => 'owner'])->save()],
            'request for a copy' => ['privacy_request_open', $request(PrivacyRequestType::Access)],
            'request for closing' => ['', $request(PrivacyRequestType::AccountClosure)],
            'stored backup' => ['backups_stored', fn (self $t, Customer $c) => $t->backup($c, 'verified')],
            'failed backup with stored parts' => ['backups_stored', fn (self $t, Customer $c) => $t->backup($c, 'failed')],
            'deleted backup' => ['', fn (self $t, Customer $c) => $t->backup($c, 'deleted', true)],
            'forgotten draft offer' => ['offer_open', fn (self $t, Customer $c) => $t->offer($c, 'draft', null, null)],
            'paid offer without the work done' => ['offer_open', fn (self $t, Customer $c) => $t->offer($c, 'paid', 200, null)],
            'expired offer' => ['', fn (self $t, Customer $c) => $t->offer($c, 'expired', null, null)],
            'open dispute' => ['dispute_open', fn (self $t, Customer $c) => $t->dispute($c, 'needs_response')],
            'open dispute of an unknown customer' => ['dispute_open', fn (self $t, Customer $c) => $t->dispute(null, 'needs_response')],
            'dispute of someone else' => ['', fn (self $t, Customer $c) => $t->dispute(Customer::factory()->create(), 'needs_response')],
            'dispute settled by the Owner' => ['', fn (self $t, Customer $c) => $t->dispute($c, 'unknown', 'resolved')],
            'lost dispute' => ['', fn (self $t, Customer $c) => $t->dispute($c, 'lost')],
            'mail not sent yet' => ['mail_waiting', fn (self $t, Customer $c) => $t->mail($c)],
            'order in progress' => ['recent_order', fn (self $t, Customer $c) => $t->order($c, 9)->forceFill(['customer_id' => null])->save()],
            'old order' => ['', fn (self $t, Customer $c) => $t->order($c, 11)],
            'Stripe notification not processed' => ['stripe_notification_unsettled', fn () => StripeWebhookInbox::query()->forceCreate(['stripe_event_id' => 'evt_x', 'type' => 'invoice.paid', 'livemode' => false, 'payload' => '{}', 'status' => 'failed'])],
        ];
    }

    #[DataProvider('blockers')]
    public function test_an_unfinished_matter_keeps_the_account(string $code, Closure $arrange): void
    {
        $customer = $this->customer(93);
        $arrange($this, $customer);

        $this->assertSame($code, (string) app(AccountClosing::class)->blocker($customer->refresh()));
        $this->run90();
        $this->assertSame($code === '', $customer->refresh()->isAnonymized());
        $this->assertSame($code === '', $this->systemState() === 'healthy', 'The Owner sees an account that waits too long.');
        if ($code !== '') {
            $this->assertFalse(app(AccountClosing::class)->close($customer), 'checked again under the lock');
        }
    }

    public function test_one_waiting_account_does_not_hold_back_the_others_and_the_limit_counts_closed_ones(): void
    {
        $waiting = $this->customer(120);
        $this->mail($waiting);
        [$first, $second] = [$this->customer(110), $this->customer(100)];

        $this->artisan('privacy:close-ended-accounts --limit=1')->assertSuccessful();
        $this->assertSame([false, true, false], [$waiting->refresh()->isAnonymized(), $first->refresh()->isAnonymized(), $second->refresh()->isAnonymized()]);
    }

    public function test_off_by_default_strict_and_never_in_recovery(): void
    {
        $this->assertFalse((require base_path('config/privacy.php'))['account_closing']['enabled']);
        $customer = $this->customer(200);
        foreach ([['privacy.account_closing.enabled' => false], ['privacy.account_closing.enabled' => 'true'], ['privacy.account_closing.enabled' => true, 'platform.recovery_mode' => true]] as $closed) {
            config($closed);
            $this->run90();
            $this->assertFalse(app(AccountClosing::class)->close($customer));
            $this->assertFalse($customer->refresh()->isAnonymized());
            $this->assertSame('healthy', $this->systemState());
        }
    }

    public function test_an_ended_contract_without_an_end_date_is_reported(): void
    {
        $this->customer(null);
        $this->assertSame('attention', $this->systemState());
    }

    public function test_a_late_event_sends_no_mail_to_a_closed_account(): void
    {
        Mail::fake();
        $customer = $this->customer();
        $this->run90();
        $mail = $this->mail($customer->refresh());

        (new ProcessBillingEmailOutboxJob($mail->id))->handle();

        $this->assertSame('cancelled', $mail->refresh()->status);
        Mail::assertNothingOutgoing();
    }

    public function test_the_owner_finds_a_closed_account_by_the_address_of_its_order(): void
    {
        $customer = $this->customer();
        $email = $this->order($customer)->email;
        $this->run90();

        $this->asOwner();
        $this->get(route('owner.customers.index', ['q' => $email]))->assertOk()->assertSee($customer->uuid);
        $this->get(route('owner.customers.show', $customer))->assertOk()->assertSee('Anna Minta')->assertSee($email)->assertSee(__('owner.customers.closed_account'))->assertDontSee('id="customer-edit"', false);
    }

    private function backup(Customer $customer, string $status, bool $gone = false): void
    {
        Backup::query()->forceCreate(['uuid' => (string) Str::uuid(), 'type' => 'full', 'reason' => 'manual', 'status' => $status, 'storage_provider' => 'local',
            'objects_deleted_at' => $gone ? now() : null, 'website_id' => Website::factory()->create(['customer_id' => $customer->id])->id]);
    }

    private function dispute(?Customer $customer, string $external, string $status = 'open'): void
    {
        BillingReconciliationMarker::query()->forceCreate(['uuid' => (string) Str::uuid(), 'kind' => 'dispute', 'stripe_object_id' => 'dp_1', 'customer_id' => $customer?->id,
            'amount' => 1, 'currency' => 'HUF', 'external_status' => $external, 'status' => $status, 'stripe_event_id' => 'evt_d', 'last_stripe_event_id' => 'evt_d', 'last_stripe_event_at' => now()]);
    }

    /** A closed account that bought through checkout, as Stripe knows it. */
    private function closedBuyer(): Subscription
    {
        $customer = $this->customer();
        $subscription = $customer->subscriptions()->first();
        $order = $this->order($customer);
        $order->forceFill(['stripe_customer_id' => $customer->stripe_customer_id, 'stripe_subscription_id' => $subscription->stripe_subscription_id])->save();
        $subscription->forceFill(['checkout_intent_id' => $order->id, 'stripe_customer_id' => $customer->stripe_customer_id, 'billing_source' => 'stripe'])->save();
        $this->run90();
        $this->assertTrue($customer->refresh()->isAnonymized());

        return $subscription->refresh();
    }

    /** @return array<string, mixed> */
    private function paidInvoice(Subscription $subscription): array
    {
        return ['id' => 'in_late', 'object' => 'invoice', 'status' => 'paid', 'billing_reason' => 'subscription_cycle', 'created' => now()->timestamp,
            'customer' => $subscription->stripe_customer_id, 'currency' => 'huf', 'total' => 899000, 'amount_paid' => 899000, 'amount_due' => 0,
            'parent' => ['subscription_details' => ['subscription' => $subscription->stripe_subscription_id, 'metadata' => ['checkout_intent' => $subscription->checkoutIntent->uuid]]],
            'status_transitions' => ['paid_at' => now()->timestamp], 'lines' => ['data' => []]];
    }

    public function test_a_late_payment_of_a_closed_account_is_recorded_and_only_the_owner_is_told(): void
    {
        config(['mail.notices.owner_payment' => true]);
        Mail::fake();
        $this->owner();
        $subscription = $this->closedBuyer();
        $this->useWebhookSecret();

        $this->stripeEvent('invoice.paid', $this->paidInvoice($subscription))->assertSuccessful();

        $this->assertSame(['processed'], StripeWebhookInbox::query()->pluck('status')->all());
        $this->assertDatabaseHas('billing_invoices', ['stripe_invoice_id' => 'in_late', 'invoice_status' => 'paid', 'customer_id' => $subscription->customer_id]);
        BillingEmailOutbox::query()->where('status', 'pending')->each(fn (BillingEmailOutbox $row) => (new ProcessBillingEmailOutboxJob($row->id))->handle());
        $this->assertSame(['owner_payment_received'], BillingEmailOutbox::query()->where('status', 'sent')->pluck('notification')->all());
        $this->assertSame(0, BillingEmailOutbox::query()->whereNotIn('status', ['sent', 'cancelled'])->count());
        Mail::assertSentCount(1);
        Mail::assertSent(OwnerPaymentReceived::class);
        $this->assertTrue($subscription->customer->refresh()->isAnonymized());
        $this->assertFalse($subscription->customer->active);
    }

    public function test_reconciliation_with_stripe_still_works_for_a_closed_account(): void
    {
        $subscription = $this->closedBuyer();
        $invoice = json_decode(json_encode($this->paidInvoice($subscription)));
        $this->app->instance(StripeSubscriptionReader::class, new class($subscription, $invoice) implements StripeSubscriptionReader
        {
            public function __construct(private Subscription $subscription, private object $invoice) {}

            public function retrieve(string $stripeSubscriptionId): object
            {
                return (object) ['id' => $stripeSubscriptionId, 'customer' => $this->subscription->stripe_customer_id, 'status' => 'canceled', 'cancel_at_period_end' => false,
                    'ended_at' => $this->subscription->ended_at->timestamp, 'canceled_at' => $this->subscription->ended_at->timestamp,
                    'metadata' => (object) ['checkout_intent' => $this->subscription->checkoutIntent->uuid], 'latest_invoice' => $this->invoice,
                    'items' => (object) ['data' => [(object) ['price' => (object) ['id' => $this->subscription->stripe_price_id, 'unit_amount' => 899000, 'currency' => 'huf'],
                        'current_period_start' => now()->subDays(120)->timestamp, 'current_period_end' => $this->subscription->ended_at->timestamp]]]];
            }
        });

        $this->assertSame(0, app(ReconcileStripeSubscriptions::class)->run()['failed']);
        $this->assertSame('healthy', $subscription->refresh()->reconciliation_status);
        $this->assertSame(SubscriptionStatus::Canceled, $subscription->status);
    }

    public function test_a_new_purchase_makes_a_new_account_and_never_attaches_to_the_closed_one(): void
    {
        Mail::fake();
        $closed = $this->closedBuyer()->customer;
        $email = $closed->checkoutIntents()->value('email');
        $new = $closed->replicate(['uuid', 'stripe_customer_id'])->forceFill(['email' => $email, 'first_name' => 'Anna', 'last_name' => 'Minta']);
        $order = $this->order($new);

        $customer = app(ProvisionCustomer::class)->forIntent($order, 'cus_new');
        $this->assertNotSame($closed->id, $customer->id);
        $this->assertSame($email, $customer->email);
        $this->assertNotNull($customer->user);

        $order = $this->order($new);
        $order->forceFill(['customer_id' => $closed->id])->save();
        $this->expectException(UnexpectedValueException::class);
        app(ProvisionCustomer::class)->forIntent($order->refresh(), $closed->stripe_customer_id);
    }

    public function test_a_closed_website_is_no_longer_monitored_and_leaves_no_open_incident(): void
    {
        Queue::fake();
        $customer = $this->customer();
        $website = Website::factory()->create(['customer_id' => $customer->id, 'connector_status' => 'connected', 'status' => 'connected']);
        $open = Website::factory()->create(['customer_id' => $this->customer(1)->id]);
        foreach ([$website, $open] as $site) {
            MonitoringIncident::query()->forceCreate(['incident_key' => hash('sha256', $site->uuid), 'correlation_key' => hash('sha256', $site->uuid), 'check_id' => 'website.http', 'scope' => 'website', 'subject_type' => 'website', 'subject_id' => $site->uuid,
                'severity' => 'critical', 'status' => 'open', 'reason_code' => 'HTTP_UNREACHABLE', 'opened_at' => now(), 'last_observed_at' => now()]);
        }
        $this->run90();

        $this->assertSame([$open->uuid], MonitoringIncident::query()->where('status', 'open')->whereIn('subject_id', [$website->uuid, $open->uuid])->pluck('subject_id')->all());
        $this->assertSame(['revoked', 'disconnected'], [$website->refresh()->connector_status->value, $website->status->value]);
        $this->artisan('monitoring:run');
        // Only this test's websites: on the shared MySQL of the full suite the total is not this test's to know.
        Queue::assertPushed(RunWebsiteProbe::class, fn (RunWebsiteProbe $job) => $job->websiteId === $open->id);
        Queue::assertNotPushed(RunWebsiteProbe::class, fn (RunWebsiteProbe $job) => $job->websiteId === $website->id);
    }

    public function test_a_closed_account_cannot_be_filled_or_reopened_again(): void
    {
        $customer = $this->customer();
        $case = $customer->privacyRequests()->forceCreate(['uuid' => (string) Str::uuid(), 'customer_id' => $customer->id, 'request_type' => 'account_closure', 'status' => 'access_restricted',
            'active_request_key' => 'active', 'idempotency_hash' => hash('sha256', 'x'), 'source' => 'owner_console', 'requested_at' => now()]);
        $this->run90();

        $this->assertSame(['completed', null], [$case->refresh()->status->value, $case->active_request_key]);
        $this->asOwner();
        $this->put(route('owner.customers.update', $customer), ['first_name' => 'Anna', 'last_name' => 'Minta', 'customer_type' => 'individual', 'country_code' => 'HU'])->assertStatus(409);
        $this->assertSame('Deleted', $customer->refresh()->first_name);

        // A stale model from before the closing must not get a new plan either.
        $this->expectException(ValidationException::class);
        app(InternalPlans::class)->assign($customer->forceFill(['active' => true]), InternalPlan::cases()[0], ProductType::cases()[0], null, null, null, $this->owner());
    }

    private function mail(Customer $customer): BillingEmailOutbox
    {
        return BillingEmailOutbox::query()->forceCreate(['event_key' => (string) Str::uuid(), 'customer_id' => $customer->id, 'notification' => 'subscription_canceled',
            'subscription_id' => $customer->subscriptions()->value('id'), 'locale' => 'en', 'status' => 'pending']);
    }

    private function systemState(): string
    {
        return collect(app(SystemStatus::class)->checks())->firstWhere('key', 'account_closing')->status->value;
    }
}
