<?php

namespace Tests\Feature\Privacy;

use App\Models\BillingEmailOutbox;
use App\Models\Customer;
use App\Models\StripeEvent;
use App\Models\StripeWebhookInbox;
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
        $this->event('evt_unknown', 400, recorded: false);
        $mails = [];
        foreach ([['sent', 29], ['sent', 30], ['sent', 179], ['sent', 180], ['failed', 180], ['pending', 400], ['processing', 400]] as [$status, $days]) {
            $mails[$status.$days] = $this->mail($status, $days);
        }
        $confirmation = $this->mail('sent', 400, 'order_confirmation');
        foreach ([29, 30] as $days) {
            DB::table('failed_jobs')->insert(['uuid' => (string) Str::uuid(), 'connection' => 'database', 'queue' => 'default', 'payload' => '{}', 'exception' => 'x', 'failed_at' => now()->subDays($days)]);
        }

        $expected = ['stripe_event_contents' => 1, 'mail_contents' => 5, 'mail_records' => 2, 'failed_tasks' => 1];
        $this->assertSame($expected, app(ShortRetention::class)->due());
        $this->artisan('privacy:expire-short-lived --dry-run')->assertSuccessful();
        $this->assertSame($expected, app(ShortRetention::class)->due(), 'A dry run deletes nothing.');

        $this->artisan('privacy:expire-short-lived')->assertSuccessful();

        $this->assertEqualsCanonicalizing(['evt_young', 'evt_waiting', 'evt_unknown'], StripeWebhookInbox::query()->pluck('stripe_event_id')->all());
        $this->assertTrue(StripeEvent::query()->where('stripe_event_id', 'evt_due')->exists(), 'A repeated event must still be recognised.');
        $this->assertEqualsCanonicalizing([$mails['sent29'], $mails['sent30'], $mails['sent179'], $mails['pending400'], $mails['processing400'], $confirmation], BillingEmailOutbox::query()->pluck('id')->all());
        $this->assertEqualsCanonicalizing([$mails['sent29'], $mails['pending400'], $mails['processing400']], BillingEmailOutbox::query()->whereNotNull('payload')->pluck('id')->all());
        $this->assertSame(1, DB::table('failed_jobs')->count());
        $this->assertSame(0, array_sum(app(ShortRetention::class)->due()));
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
