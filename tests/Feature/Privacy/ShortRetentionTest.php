<?php

namespace Tests\Feature\Privacy;

use App\Connector\HealthStatus;
use App\Models\BillingEmailOutbox;
use App\Models\CheckoutIntent;
use App\Models\Customer;
use App\Models\CustomerBillingIdentity;
use App\Models\StripeEvent;
use App\Models\StripeWebhookInbox;
use App\Models\Subscription;
use App\Owner\SystemStatus;
use App\Privacy\ShortRetention;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Str;
use Tests\TestCase;

class ShortRetentionTest extends TestCase
{
    use RefreshDatabase;

    private Customer $customer;

    protected function setUp(): void
    {
        parent::setUp();
        $this->freezeSecond();
        config(['privacy.short_retention.enabled' => true, 'platform.recovery_mode' => false]);
        $this->customer = Customer::factory()->create();
    }

    public function test_finished_data_goes_at_the_promised_age_and_everything_else_stays(): void
    {
        $this->event('evt_due', 30);
        $this->event('evt_young', 29);
        $this->event('evt_waiting', 400, 'failed');
        $this->event('evt_received', 400, 'received');
        $this->event('evt_processing', 400, 'processing');
        $this->event('evt_unknown', 400, recorded: false);
        $mails = [];
        foreach ([['sent', 29], ['sent', 30], ['sent', 179], ['sent', 180], ['failed', 180], ['cancelled', 180], ['delivery_unknown', 180], ['pending', 400], ['processing', 400]] as [$status, $days]) {
            $mails[$status.$days] = $this->mail($status, $days);
        }
        $confirmation = $this->mail('sent', 400, 'order_confirmation');
        foreach ([29, 30] as $days) {
            DB::table('failed_jobs')->insert(['uuid' => (string) Str::uuid(), 'connection' => 'database', 'queue' => 'default', 'payload' => '{}', 'exception' => 'x', 'failed_at' => now()->subDays($days)]);
        }

        foreach (['live' => 119, 'old' => 121] as $id => $minutes) {
            DB::table('sessions')->insert(['id' => $id, 'ip_address' => '192.0.2.1', 'payload' => '', 'last_activity' => now()->subMinutes($minutes)->getTimestamp()]);
        }
        foreach (['valid@example.com' => 6, 'old@example.com' => 8] as $email => $days) {
            DB::table('password_reset_tokens')->insert(['email' => $email, 'token' => 'x', 'created_at' => now()->subDays($days)]);
        }

        foreach (['valid@example.com' => 71, 'old@example.com' => 73] as $email => $hours) {
            DB::table('staff_invitation_tokens')->insert(['email' => $email, 'token' => 'x', 'created_at' => now()->subHours($hours)]);
        }

        $expected = ['stripe_event_contents' => 1, 'mail_contents' => 7, 'mail_records' => 4, 'failed_tasks' => 1, 'expired_sessions' => 1, 'expired_password_links' => 1,
            'expired_staff_invitations' => 1, 'unpaid_orders' => 0, 'unpaid_order_vat_checks' => 0];
        $this->assertSame($expected, app(ShortRetention::class)->due());
        $this->artisan('privacy:expire-short-lived --dry-run')->assertSuccessful();
        $this->assertSame($expected, app(ShortRetention::class)->due(), 'A dry run deletes nothing.');

        $this->artisan('privacy:expire-short-lived')->assertSuccessful();

        $this->assertEqualsCanonicalizing(['evt_young', 'evt_waiting', 'evt_received', 'evt_processing', 'evt_unknown'], StripeWebhookInbox::query()->pluck('stripe_event_id')->all());
        $this->assertTrue(StripeEvent::query()->where('stripe_event_id', 'evt_due')->exists(), 'A repeated event must still be recognised.');
        $this->assertEqualsCanonicalizing([$mails['sent29'], $mails['sent30'], $mails['sent179'], $mails['pending400'], $mails['processing400'], $confirmation], BillingEmailOutbox::query()->pluck('id')->all());
        $this->assertEqualsCanonicalizing([$mails['sent29'], $mails['pending400'], $mails['processing400']], BillingEmailOutbox::query()->whereNotNull('payload')->pluck('id')->all());
        $this->assertSame(1, DB::table('failed_jobs')->count());
        $this->assertSame(['live'], DB::table('sessions')->pluck('id')->all());
        $this->assertSame(['valid@example.com'], DB::table('password_reset_tokens')->pluck('email')->all());
        $this->assertSame(['valid@example.com'], DB::table('staff_invitation_tokens')->pluck('email')->all());
        $this->assertSame(0, array_sum(app(ShortRetention::class)->due()));
    }

    public function test_only_orders_that_led_to_nothing_go_after_ninety_days(): void
    {
        $order = function (string $status, int $days, array $more = []): int {
            return CheckoutIntent::query()->forceCreate($more + ['status' => $status, 'email' => 'buyer@example.com', 'first_name' => 'Teszt', 'last_name' => 'Elek', 'country' => 'HU',
                'product_type' => 'wordpress', 'plan' => 'basic', 'interval' => 'monthly', 'market' => 'HU', 'currency' => 'HUF', 'amount' => 899000,
                'tax_treatment' => 'final_price_no_vat_added', 'stripe_price_id' => 'price_x', 'created_at' => now()->subDays($days)])->id;
        };
        foreach (['pending', 'checkout_created', 'cancelled', 'expired', 'failed'] as $status) {
            $order($status, 90);
        }
        $order('expired', 90, ['stripe_payment_status' => 'unpaid']);
        $withSubscription = $order('expired', 400);
        Subscription::factory()->create(['checkout_intent_id' => $withSubscription]);
        $identity = CustomerBillingIdentity::query()->forceCreate(['customer_id' => $this->customer->id, 'version' => 1, 'source' => 'profile', 'customer_type' => 'individual', 'legal_name' => 'Teszt Elek', 'country_code' => 'HU'])->id;
        $kept = [
            $order('expired', 89),
            $order('completed', 400, ['completed_at' => now()->subDays(400)]),
            $order('completed', 400),
            $order('expired', 400, ['completed_at' => now()->subDays(400)]),
            $order('expired', 400, ['stripe_payment_status' => 'paid']),
            $order('expired', 400, ['stripe_payment_status' => 'no_payment_required']),
            $order('checkout_created', 400, ['stripe_payment_status' => 'unpaid', 'stripe_subscription_id' => 'sub_pending']),
            $order('expired', 400, ['stripe_subscription_id' => 'sub_x']),
            $order('cancelled', 400, ['billing_identity_id' => $identity]),
            $withSubscription,
        ];

        // A paid order whose event could not be processed looks exactly like an unpaid one.
        foreach (['failed', 'received', 'processing'] as $status) {
            $this->event('evt_'.$status, 1, $status);
            $this->assertSame(0, app(ShortRetention::class)->apply(100)['unpaid_orders'], $status);
            StripeWebhookInbox::query()->where('stripe_event_id', 'evt_'.$status)->update(['status' => 'processed']);
        }

        $this->assertSame(6, app(ShortRetention::class)->apply(100)['unpaid_orders']);
        $this->assertEqualsCanonicalizing($kept, CheckoutIntent::query()->pluck('id')->all());
    }

    public function test_the_owner_sees_when_the_daily_run_does_not_work(): void
    {
        $status = fn () => collect(app(SystemStatus::class)->checks())->firstWhere('key', 'short_retention')->status;
        $this->event('evt_a', 31);
        $this->assertSame(HealthStatus::Healthy, $status(), 'Due since yesterday: the next run takes it.');
        $this->event('evt_b', 32);
        $this->assertSame(HealthStatus::Attention, $status());
        config(['privacy.short_retention.enabled' => false]);
        $this->assertSame(HealthStatus::Healthy, $status(), 'Off is the default, not a fault.');
    }

    public function test_it_is_off_by_default_and_large_amounts_go_in_several_steps(): void
    {
        $this->assertFalse((require base_path('config/privacy.php'))['short_retention']['enabled']);
        $rows = array_map(fn (int $i) => ['id' => 's'.$i, 'payload' => '', 'last_activity' => 1], range(1, 1201));
        foreach (array_chunk($rows, 200) as $chunk) {
            DB::table('sessions')->insert($chunk);
        }
        $this->assertSame(1201, app(ShortRetention::class)->apply(5000)['expired_sessions']);
    }

    public function test_it_deletes_nothing_while_off_or_in_recovery_mode_and_respects_the_limit(): void
    {
        foreach (['a', 'b', 'c'] as $id) {
            $this->event('evt_'.$id, 60);
        }
        config(['privacy.short_retention.enabled' => 'true']);
        $this->artisan('privacy:expire-short-lived')->assertSuccessful()->expectsOutputToContain('Off: nothing was deleted');
        config(['privacy.short_retention.enabled' => true, 'platform.recovery_mode' => true]);
        $this->artisan('privacy:expire-short-lived')->assertSuccessful()->expectsOutputToContain('Off: nothing was deleted');
        $this->assertSame([], app(ShortRetention::class)->apply(10));
        $this->assertSame(3, StripeWebhookInbox::query()->count());

        config(['platform.recovery_mode' => false]);
        $this->artisan('privacy:expire-short-lived --limit=2')->assertSuccessful();
        $this->assertSame(1, StripeWebhookInbox::query()->count());
    }

    private function event(string $id, int $days, string $status = 'processed', bool $recorded = true): void
    {
        StripeWebhookInbox::query()->forceCreate(['stripe_event_id' => $id, 'type' => 'invoice.paid', 'livemode' => false, 'payload' => '{"email":"a@example.com"}',
            'status' => $status, 'created_at' => now()->subDays($days)]);
        if ($recorded) {
            StripeEvent::query()->forceCreate(['stripe_event_id' => $id, 'type' => 'invoice.paid', 'processed_at' => now()->subDays($days)]);
        }
    }

    private function mail(string $status, int $days, string $notification = 'payment_received'): int
    {
        return BillingEmailOutbox::query()->forceCreate(['event_key' => (string) Str::uuid(), 'customer_id' => $this->customer->id, 'notification' => $notification,
            'locale' => 'hu', 'status' => $status, 'payload' => ['plan_name' => 'x'], 'created_at' => now()->subDays($days)])->id;
    }
}
