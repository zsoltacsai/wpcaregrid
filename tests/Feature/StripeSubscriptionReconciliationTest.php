<?php

namespace Tests\Feature;

use App\Billing\ReconcileStripeSubscriptions;
use App\Billing\StripeSubscriptionReader;
use App\Billing\SubscriptionStatus;
use App\Events\Platform\PlatformRecoverySignal;
use App\Models\BillingEmailOutbox;
use App\Models\BillingInvoice;
use App\Models\Customer;
use App\Models\Promotion;
use App\Models\Subscription;
use App\Models\SubscriptionOperation;
use App\Pricing\BillingInterval;
use App\Pricing\PlanTier;
use App\Pricing\PriceSelection;
use App\Pricing\PricingCatalog;
use App\Pricing\ProductType;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Event;
use Stripe\ApiRequestor;
use Stripe\HttpClient\ClientInterface;
use Tests\TestCase;

class StripeSubscriptionReconciliationTest extends TestCase
{
    use RefreshDatabase;

    public function test_provider_snapshot_repairs_missed_status_and_records_reconciliation(): void
    {
        $subscription = Subscription::factory()->create([
            'billing_source' => 'stripe',
            'status' => SubscriptionStatus::PastDue,
            'grace_started_at' => now()->subDays(2),
            'grace_ends_at' => now()->addDays(5),
            'stripe_synced_at' => now()->subHour(),
        ]);
        $this->useRemoteSnapshot($subscription, 'active');

        $result = app(ReconcileStripeSubscriptions::class)->run();

        $this->assertSame(['checked' => 1, 'reconciled' => 0, 'changed' => 1, 'failed' => 0, 'skipped' => 0], $result);
        $this->assertSame(SubscriptionStatus::Active, $subscription->fresh()->status);
        $this->assertNull($subscription->fresh()->grace_started_at);
        $this->assertSame('healthy', $subscription->fresh()->reconciliation_status);
        $this->assertNotNull($subscription->fresh()->last_reconciled_at);
        $this->assertNull($subscription->fresh()->reconciliation_error_category);
    }

    /** Found with the first real purchase: the webhook names only the discount ID, and the reconciliation did not ask for more. */
    public function test_reconciliation_learns_the_recurring_amount_of_a_coupon_that_the_webhook_only_named(): void
    {
        config(['services.stripe.secret' => 'sk_test_reader', 'services.stripe.allow_live_mode' => false]);
        Promotion::create(['code' => 'FOREVER90', 'stripe_coupon_id' => 'co_90', 'stripe_promotion_code_id' => 'promo_90', 'discount_type' => 'percent', 'percent_off' => 90, 'duration' => 'forever']);
        $subscription = Subscription::factory()->create([
            'billing_source' => 'stripe', 'plan' => 'basic', 'stripe_subscription_id' => 'sub_coupon', 'stripe_customer_id' => 'cus_coupon', 'stripe_price_id' => 'price_basic_month',
            'amount' => 899000, 'currency' => 'HUF', 'current_recurring_amount' => null, 'stripe_synced_at' => now()->subHour(),
        ]);
        // Like Stripe: an ID unless the caller asks for the object; the coupon inside stays an ID.
        $http = new class implements ClientInterface
        {
            public function request($method, $absUrl, $headers, $params, $hasFile, $apiMode = 'v1', $maxNetworkRetries = null)
            {
                $discount = in_array('discounts', $params['expand'] ?? [], true)
                    ? ['id' => 'di_90', 'object' => 'discount', 'end' => null, 'promotion_code' => 'promo_90', 'source' => ['type' => 'coupon', 'coupon' => 'co_90']]
                    : 'di_90';

                return [json_encode(['id' => 'sub_coupon', 'object' => 'subscription', 'customer' => 'cus_coupon', 'status' => 'active', 'cancel_at_period_end' => false, 'metadata' => [],
                    'discounts' => [$discount], 'latest_invoice' => null, 'schedule' => null,
                    'items' => ['object' => 'list', 'data' => [['id' => 'si_1', 'object' => 'subscription_item', 'current_period_start' => now()->timestamp, 'current_period_end' => now()->addMonth()->timestamp,
                        'price' => ['id' => 'price_basic_month', 'object' => 'price', 'unit_amount' => 899000, 'currency' => 'huf']]]]], JSON_THROW_ON_ERROR), 200, []];
            }
        };
        ApiRequestor::setHttpClient($http);
        try {
            $result = app(ReconcileStripeSubscriptions::class)->run();
        } finally {
            ApiRequestor::setHttpClient(null);
        }

        $this->assertSame(0, $result['failed']);
        $subscription->refresh();
        $this->assertSame(89900, $subscription->current_recurring_amount);
        $this->assertSame(['90.00', 'forever', 'FOREVER90'], [$subscription->discount_percent, $subscription->discount_duration, $subscription->stripe_promotion_code]);
        $this->assertSame(899000, $subscription->base_price_amount);
    }

    public function test_reconciliation_applies_a_missed_paid_invoice_through_the_invoice_lifecycle(): void
    {
        $subscription = Subscription::factory()->create([
            'billing_source' => 'stripe',
            'status' => SubscriptionStatus::PastDue,
            'last_payment_status' => 'failed',
            'grace_started_at' => now()->subDays(2),
            'grace_ends_at' => now()->addDays(5),
            'stripe_synced_at' => now()->subHour(),
        ]);
        $invoice = $this->invoice($subscription, 'paid');
        $this->useRemoteSnapshot($subscription, 'active', $invoice);

        $result = app(ReconcileStripeSubscriptions::class)->run();

        $this->assertSame(1, $result['checked']);
        $this->assertSame('paid', $subscription->fresh()->last_payment_status);
        $this->assertNull($subscription->fresh()->grace_started_at);
        $this->assertSame('paid', BillingInvoice::where('stripe_invoice_id', $invoice->id)->value('invoice_status'));
    }

    public function test_reconciliation_confirms_a_paid_pending_upgrade_from_the_invoice_price(): void
    {
        $subscription = Subscription::factory()->create([
            'billing_source' => 'stripe',
            'pending_plan' => PlanTier::Secure->value,
            'pending_interval' => 'monthly',
            'pending_stripe_price_id' => 'price_secure_target',
            'pending_pricing_version' => 1,
            'pending_change_status' => 'awaiting_payment',
            'stripe_synced_at' => now()->subHour(),
        ]);
        $operation = SubscriptionOperation::create([
            'subscription_id' => $subscription->id,
            'customer_id' => $subscription->customer_id,
            'operation' => 'upgrade',
            'operation_key' => 'reconcile-paid-upgrade-'.$subscription->id,
            'status' => 'awaiting_confirmation',
            'request_snapshot' => [
                'target_plan' => PlanTier::Secure->value,
                'target_interval' => 'monthly',
                'target_stripe_price_id' => 'price_secure_target',
                'target_pricing_version' => 1,
                'target_amount' => 2899000,
                'target_currency' => 'HUF',
            ],
        ]);
        $invoice = $this->invoice($subscription, 'paid', 'subscription_update', 'price_secure_target');
        $this->useRemoteSnapshot($subscription, 'active', $invoice);

        app(ReconcileStripeSubscriptions::class)->run();

        $this->assertSame(PlanTier::Secure, $subscription->fresh()->plan);
        $this->assertNull($subscription->fresh()->pending_change_status);
        $this->assertSame('confirmed', $operation->fresh()->status);
        $this->assertSame('paid', BillingInvoice::where('stripe_invoice_id', $invoice->id)->value('invoice_status'));
    }

    public function test_reconciliation_applies_a_missed_payment_failure_once_without_extending_grace(): void
    {
        $subscription = Subscription::factory()->create([
            'billing_source' => 'stripe',
            'status' => SubscriptionStatus::Active,
            'last_payment_status' => 'paid',
            'stripe_synced_at' => now()->subHour(),
        ]);
        $invoice = $this->invoice($subscription, 'open');
        $this->useRemoteSnapshot($subscription, 'past_due', $invoice);

        app(ReconcileStripeSubscriptions::class)->run();
        $graceStartedAt = $subscription->fresh()->grace_started_at;
        $this->travel(1)->minutes();
        app(ReconcileStripeSubscriptions::class)->run();

        $this->assertSame('failed', $subscription->fresh()->last_payment_status);
        $this->assertSame($graceStartedAt?->timestamp, $subscription->fresh()->grace_started_at?->timestamp);
        $this->assertSame(1, BillingInvoice::where('stripe_invoice_id', $invoice->id)->count());
        $this->assertSame(1, BillingEmailOutbox::where('event_key', 'invoice:'.$invoice->id.':payment-failed')->count());
    }

    public function test_reconciliation_refuses_a_latest_invoice_for_a_different_subscription(): void
    {
        $subscription = Subscription::factory()->create([
            'billing_source' => 'stripe',
            'stripe_synced_at' => now()->subHour(),
        ]);
        $invoice = $this->invoice($subscription, 'paid');
        $invoice->parent->subscription_details->subscription = 'sub_unrelated';
        $this->useRemoteSnapshot($subscription, 'active', $invoice);

        $result = app(ReconcileStripeSubscriptions::class)->run();

        $this->assertSame(1, $result['failed']);
        $this->assertSame('failed', $subscription->fresh()->reconciliation_status);
        $this->assertDatabaseMissing('billing_invoices', ['stripe_invoice_id' => $invoice->id]);
    }

    public function test_provider_identity_mismatch_fails_closed_without_mutating_subscription(): void
    {
        Event::fake();
        $subscription = Subscription::factory()->create([
            'billing_source' => 'stripe',
            'status' => SubscriptionStatus::PastDue,
            'stripe_synced_at' => now()->subHour(),
        ]);
        $this->app->instance(StripeSubscriptionReader::class, new class($subscription) implements StripeSubscriptionReader
        {
            public function __construct(private Subscription $subscription) {}

            public function retrieve(string $stripeSubscriptionId): object
            {
                return (object) [
                    'id' => $stripeSubscriptionId,
                    'customer' => 'cus_some_other_customer',
                    'status' => 'active',
                ];
            }
        });

        $result = app(ReconcileStripeSubscriptions::class)->run();

        $this->assertSame(1, $result['failed']);
        $this->assertSame(SubscriptionStatus::PastDue, $subscription->fresh()->status);
        $this->assertSame('failed', $subscription->fresh()->reconciliation_status);
        $this->assertSame('UnexpectedValueException', $subscription->fresh()->reconciliation_error_category);
        Event::assertDispatched(PlatformRecoverySignal::class, fn ($event) => $event->type === 'billing.reconciliation_failed');
    }

    public function test_reconciliation_resolves_a_pending_downgrade_when_stripe_has_no_matching_schedule(): void
    {
        foreach (config('pricing.prices') as $index => $price) {
            config(["pricing.prices.{$index}.stripe_price_id" => "price_test_m11_{$index}"]);
        }
        app()->forgetInstance(PricingCatalog::class);
        $catalog = app(PricingCatalog::class);
        $customer = Customer::factory()->create(['country_code' => 'HU']);
        $annual = $catalog->resolve(new PriceSelection(ProductType::WordPress, PlanTier::Basic, BillingInterval::Annual), 'HU', 'HUF');
        $monthly = $catalog->resolve(new PriceSelection(ProductType::WordPress, PlanTier::Basic, BillingInterval::Monthly), 'HU', 'HUF');
        $periodEnd = now()->addYear();
        $subscription = Subscription::factory()->for($customer)->create([
            'billing_source' => 'stripe', 'product_type' => ProductType::WordPress, 'plan' => PlanTier::Basic,
            'interval' => BillingInterval::Annual, 'stripe_price_id' => $monthly->stripePriceId,
            'pending_plan' => PlanTier::Basic, 'pending_interval' => BillingInterval::Monthly,
            'pending_stripe_price_id' => $monthly->stripePriceId, 'pending_pricing_version' => $monthly->version,
            'pending_change_effective_at' => $periodEnd, 'pending_change_status' => 'scheduled',
            'stripe_synced_at' => now()->subHour(),
        ]);
        $operation = SubscriptionOperation::create([
            'subscription_id' => $subscription->id, 'customer_id' => $customer->id,
            'operation' => 'downgrade', 'operation_key' => 'provider-truth-missing-schedule-'.$subscription->id,
            'status' => 'awaiting_confirmation',
            'request_snapshot' => ['target_plan' => 'basic', 'target_interval' => 'monthly', 'target_stripe_price_id' => $monthly->stripePriceId, 'scheduled' => true],
        ]);
        $this->app->instance(StripeSubscriptionReader::class, new class($subscription, $monthly->stripePriceId) implements StripeSubscriptionReader
        {
            public function __construct(private Subscription $subscription, private string $priceId) {}

            public function retrieve(string $stripeSubscriptionId): object
            {
                return (object) [
                    'id' => $stripeSubscriptionId,
                    'customer' => $this->subscription->stripe_customer_id,
                    'status' => 'active',
                    'cancel_at_period_end' => false,
                    'schedule' => null,
                    'metadata' => (object) [],
                    'items' => (object) ['data' => [(object) [
                        'price' => (object) ['id' => $this->priceId, 'unit_amount' => 899000, 'currency' => 'huf'],
                        'current_period_start' => now()->timestamp,
                        'current_period_end' => now()->addMonth()->timestamp,
                    ]]],
                ];
            }
        });

        $result = app(ReconcileStripeSubscriptions::class)->run(subscriptionId: $subscription->id);

        $this->assertSame(1, $result['changed']);
        $this->assertSame(BillingInterval::Monthly, $subscription->fresh()->interval);
        $this->assertSame($monthly->stripePriceId, $subscription->fresh()->stripe_price_id);
        $this->assertNull($subscription->fresh()->pending_change_status);
        $this->assertSame('reconciliation_required', $operation->fresh()->status);
        $this->assertSame('ProviderScheduleMissing', $operation->fresh()->error_category);
        $this->assertSame('schedule_not_confirmed', data_get($operation->fresh()->request_snapshot, 'provider_truth_resolution.result'));
        $this->assertDatabaseHas('admin_audit_events', [
            'event' => 'billing.subscription_schedule_unconfirmed',
            'subject_key' => $subscription->uuid,
        ]);
    }

    public function test_reconciliation_preserves_pending_downgrade_when_matching_stripe_schedule_is_attached(): void
    {
        foreach (config('pricing.prices') as $index => $price) {
            config(["pricing.prices.{$index}.stripe_price_id" => "price_test_m11_{$index}"]);
        }
        app()->forgetInstance(PricingCatalog::class);
        $catalog = app(PricingCatalog::class);
        $customer = Customer::factory()->create(['country_code' => 'HU']);
        $annual = $catalog->resolve(new PriceSelection(ProductType::WordPress, PlanTier::Basic, BillingInterval::Annual), 'HU', 'HUF');
        $monthly = $catalog->resolve(new PriceSelection(ProductType::WordPress, PlanTier::Basic, BillingInterval::Monthly), 'HU', 'HUF');
        $periodEnd = now()->addYear();
        $subscription = Subscription::factory()->for($customer)->create([
            'billing_source' => 'stripe', 'product_type' => ProductType::WordPress, 'plan' => PlanTier::Basic,
            'interval' => BillingInterval::Annual, 'stripe_price_id' => $annual->stripePriceId,
            'pending_plan' => PlanTier::Basic, 'pending_interval' => BillingInterval::Monthly,
            'pending_stripe_price_id' => $monthly->stripePriceId, 'pending_pricing_version' => $monthly->version,
            'pending_change_effective_at' => $periodEnd, 'pending_change_status' => 'scheduled',
            'stripe_synced_at' => now()->subHour(),
        ]);
        $operation = SubscriptionOperation::create([
            'subscription_id' => $subscription->id, 'customer_id' => $customer->id,
            'operation' => 'downgrade', 'operation_key' => 'provider-truth-valid-schedule-'.$subscription->id,
            'status' => 'awaiting_confirmation',
            'request_snapshot' => ['target_plan' => 'basic', 'target_interval' => 'monthly', 'target_stripe_price_id' => $monthly->stripePriceId, 'scheduled' => true, 'provider_schedule_id' => 'sub_sched_test'],
        ]);
        $schedule = (object) [
            'id' => 'sub_sched_test', 'status' => 'active', 'subscription' => $subscription->stripe_subscription_id,
            'metadata' => (object) ['caregrid_operation_uuid' => $operation->uuid, 'caregrid_target_price_id' => $monthly->stripePriceId],
            'phases' => ['data' => [(object) [
                'start_date' => $periodEnd->timestamp,
                'items' => ['data' => [(object) ['price' => $monthly->stripePriceId]]],
            ]]],
        ];
        $this->app->instance(StripeSubscriptionReader::class, new class($subscription, $annual->stripePriceId, $schedule) implements StripeSubscriptionReader
        {
            public function __construct(private Subscription $subscription, private string $priceId, private object $schedule) {}

            public function retrieve(string $stripeSubscriptionId): object
            {
                return (object) [
                    'id' => $stripeSubscriptionId, 'customer' => $this->subscription->stripe_customer_id,
                    'status' => 'active', 'cancel_at_period_end' => false, 'schedule' => $this->schedule,
                    'metadata' => (object) [],
                    'items' => (object) ['data' => [(object) [
                        'price' => (object) ['id' => $this->priceId, 'unit_amount' => 8990000, 'currency' => 'huf'],
                        'current_period_start' => now()->timestamp,
                        'current_period_end' => $this->subscription->current_period_end->timestamp,
                    ]]],
                ];
            }
        });

        $result = app(ReconcileStripeSubscriptions::class)->run(subscriptionId: $subscription->id);

        $this->assertSame(1, $result['reconciled']);
        $this->assertSame(0, $result['changed']);
        $this->assertSame('scheduled', $subscription->fresh()->pending_change_status);
        $this->assertSame(BillingInterval::Annual, $subscription->fresh()->interval);
    }

    public function test_reconciliation_rejects_schedules_with_wrong_target_or_effective_boundary(): void
    {
        foreach (config('pricing.prices') as $index => $price) {
            config(["pricing.prices.{$index}.stripe_price_id" => "price_test_m11_{$index}"]);
        }
        app()->forgetInstance(PricingCatalog::class);
        $catalog = app(PricingCatalog::class);
        $annual = $catalog->resolve(new PriceSelection(ProductType::WordPress, PlanTier::Basic, BillingInterval::Annual), 'HU', 'HUF');
        $monthly = $catalog->resolve(new PriceSelection(ProductType::WordPress, PlanTier::Basic, BillingInterval::Monthly), 'HU', 'HUF');

        foreach (['target_price', 'effective_boundary'] as $mismatch) {
            $customer = Customer::factory()->create(['country_code' => 'HU']);
            $periodEnd = now()->addYear();
            $subscription = Subscription::factory()->for($customer)->create([
                'billing_source' => 'stripe', 'product_type' => ProductType::WordPress, 'plan' => PlanTier::Basic,
                'interval' => BillingInterval::Annual, 'stripe_price_id' => $annual->stripePriceId,
                'pending_plan' => PlanTier::Basic, 'pending_interval' => BillingInterval::Monthly,
                'pending_stripe_price_id' => $monthly->stripePriceId, 'pending_pricing_version' => $monthly->version,
                'pending_change_effective_at' => $periodEnd, 'pending_change_status' => 'scheduled',
                'stripe_synced_at' => now()->subHour(),
            ]);
            $operation = SubscriptionOperation::create([
                'subscription_id' => $subscription->id, 'customer_id' => $customer->id,
                'operation' => 'downgrade', 'operation_key' => 'provider-truth-bad-schedule-'.$mismatch.'-'.$subscription->id,
                'status' => 'awaiting_confirmation',
                'request_snapshot' => [
                    'target_plan' => 'basic', 'target_interval' => 'monthly',
                    'target_stripe_price_id' => $monthly->stripePriceId, 'scheduled' => true,
                    'provider_schedule_id' => 'sub_sched_'.$mismatch,
                ],
            ]);
            $schedule = (object) [
                'id' => 'sub_sched_'.$mismatch, 'status' => 'active',
                'subscription' => $subscription->stripe_subscription_id,
                'metadata' => (object) [
                    'caregrid_operation_uuid' => $operation->uuid,
                    'caregrid_target_price_id' => $monthly->stripePriceId,
                ],
                'phases' => ['data' => [(object) [
                    'start_date' => $mismatch === 'effective_boundary' ? $periodEnd->copy()->addDay()->timestamp : $periodEnd->timestamp,
                    'items' => ['data' => [(object) ['price' => $mismatch === 'target_price' ? $annual->stripePriceId : $monthly->stripePriceId]]],
                ]]],
            ];
            $this->app->instance(StripeSubscriptionReader::class, new class($subscription, $annual->stripePriceId, $schedule) implements StripeSubscriptionReader
            {
                public function __construct(private Subscription $subscription, private string $priceId, private object $schedule) {}

                public function retrieve(string $stripeSubscriptionId): object
                {
                    return (object) [
                        'id' => $stripeSubscriptionId, 'customer' => $this->subscription->stripe_customer_id,
                        'status' => 'active', 'cancel_at_period_end' => false, 'schedule' => $this->schedule,
                        'metadata' => (object) [],
                        'items' => (object) ['data' => [(object) [
                            'price' => (object) ['id' => $this->priceId, 'unit_amount' => 8990000, 'currency' => 'huf'],
                            'current_period_start' => now()->timestamp,
                            'current_period_end' => $this->subscription->current_period_end->timestamp,
                        ]]],
                    ];
                }
            });

            app(ReconcileStripeSubscriptions::class)->run(subscriptionId: $subscription->id);

            $this->assertNull($subscription->fresh()->pending_change_status, $mismatch);
            $this->assertSame('reconciliation_required', $operation->fresh()->status, $mismatch);
        }
    }

    public function test_bounded_reconciliation_advances_past_the_first_batch(): void
    {
        $subscriptions = collect(range(1, 3))->map(fn () => Subscription::factory()->create([
            'billing_source' => 'stripe',
            'stripe_synced_at' => now()->subHour(),
            'last_reconciled_at' => null,
        ]));
        $reader = new class implements StripeSubscriptionReader
        {
            public array $retrieved = [];

            public function retrieve(string $stripeSubscriptionId): object
            {
                $this->retrieved[] = $stripeSubscriptionId;
                $subscription = Subscription::query()->where('stripe_subscription_id', $stripeSubscriptionId)->firstOrFail();

                return (object) [
                    'id' => $stripeSubscriptionId,
                    'customer' => $subscription->stripe_customer_id,
                    'status' => 'active',
                    'cancel_at_period_end' => false,
                    'metadata' => (object) [],
                    'items' => (object) ['data' => [(object) [
                        'price' => (object) ['id' => $subscription->stripe_price_id, 'unit_amount' => 1899000, 'currency' => 'huf'],
                        'current_period_start' => now()->timestamp,
                        'current_period_end' => now()->addMonth()->timestamp,
                    ]]],
                ];
            }
        };
        $this->app->instance(StripeSubscriptionReader::class, $reader);

        $firstBatch = app(ReconcileStripeSubscriptions::class)->run(limit: 2);
        $this->travel(1)->minutes();
        $secondBatch = app(ReconcileStripeSubscriptions::class)->run(limit: 2);

        $this->assertSame(2, $firstBatch['checked']);
        $this->assertSame(2, $secondBatch['checked']);
        $this->assertCount(3, array_unique($reader->retrieved));
        $this->assertTrue($subscriptions->every(fn (Subscription $subscription) => $subscription->fresh()->last_reconciled_at !== null));
    }

    public function test_reconciliation_does_not_overwrite_a_webhook_update_that_arrived_during_fetch(): void
    {
        $subscription = Subscription::factory()->create([
            'billing_source' => 'stripe',
            'status' => SubscriptionStatus::PastDue,
            'stripe_synced_at' => now()->subHour(),
        ]);
        $this->app->instance(StripeSubscriptionReader::class, new class($subscription) implements StripeSubscriptionReader
        {
            public function __construct(private Subscription $subscription) {}

            public function retrieve(string $stripeSubscriptionId): object
            {
                $this->subscription->forceFill(['stripe_synced_at' => now(), 'status' => SubscriptionStatus::Canceled])->save();

                return (object) [
                    'id' => $stripeSubscriptionId,
                    'customer' => $this->subscription->stripe_customer_id,
                    'status' => 'active',
                    'items' => (object) ['data' => [(object) [
                        'price' => (object) ['id' => $this->subscription->stripe_price_id, 'unit_amount' => 1899000, 'currency' => 'huf'],
                        'current_period_start' => now()->timestamp,
                        'current_period_end' => now()->addMonth()->timestamp,
                    ]]],
                    'metadata' => (object) [],
                ];
            }
        });

        $result = app(ReconcileStripeSubscriptions::class)->run();

        $this->assertSame(1, $result['skipped']);
        $this->assertSame(SubscriptionStatus::Canceled, $subscription->fresh()->status);
        $this->assertSame('skipped_concurrent_update', $subscription->fresh()->reconciliation_status);
    }

    private function useRemoteSnapshot(Subscription $subscription, string $status, ?object $latestInvoice = null): void
    {
        $this->app->instance(StripeSubscriptionReader::class, new class($subscription, $status, $latestInvoice) implements StripeSubscriptionReader
        {
            public function __construct(private Subscription $subscription, private string $status, private ?object $latestInvoice) {}

            public function retrieve(string $stripeSubscriptionId): object
            {
                return (object) [
                    'id' => $stripeSubscriptionId,
                    'customer' => $this->subscription->stripe_customer_id,
                    'status' => $this->status,
                    'cancel_at_period_end' => false,
                    'metadata' => (object) [],
                    'latest_invoice' => $this->latestInvoice,
                    'items' => (object) ['data' => [(object) [
                        'price' => (object) ['id' => $this->subscription->stripe_price_id, 'unit_amount' => 1899000, 'currency' => 'huf'],
                        'current_period_start' => now()->timestamp,
                        'current_period_end' => now()->addMonth()->timestamp,
                    ]]],
                ];
            }
        });
    }

    private function invoice(Subscription $subscription, string $status, string $billingReason = 'subscription_cycle', ?string $priceId = null): object
    {
        return (object) [
            'id' => 'in_reconcile_'.$status,
            'object' => 'invoice',
            'status' => $status,
            'billing_reason' => $billingReason,
            'created' => now()->subHour()->timestamp,
            'customer' => $subscription->stripe_customer_id,
            'subscription' => $subscription->stripe_subscription_id,
            'parent' => (object) ['subscription_details' => (object) ['subscription' => $subscription->stripe_subscription_id]],
            'status_transitions' => (object) ['paid_at' => $status === 'paid' ? now()->subMinutes(5)->timestamp : null],
            'currency' => 'huf',
            'total' => 1899000,
            'amount_paid' => $status === 'paid' ? 1899000 : 0,
            'amount_due' => $status === 'paid' ? 0 : 1899000,
            'attempted' => $status === 'open',
            'attempt_count' => $status === 'open' ? 1 : 0,
            'lines' => (object) ['data' => $priceId ? [(object) ['pricing' => (object) ['price_details' => (object) ['price' => $priceId]]]] : []],
        ];
    }
}
