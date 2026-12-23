<?php

namespace Tests\Feature;

use App\Billing\ReconciliationMarkers;
use App\Models\AdminAuditEvent;
use App\Models\BillingEmailOutbox;
use App\Models\BillingInvoice;
use App\Models\BillingReconciliationMarker as Marker;
use App\Models\Customer;
use App\Models\InvoiceIntent;
use App\Models\StripeEvent;
use App\Models\Subscription;
use App\Models\User;
use App\Owner\BusinessMetrics;
use App\Release\ProductionOwnerMutations;
use App\Release\ProductionOwnerSurfaces;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Facades\Mail;
use Illuminate\Support\Facades\Queue;
use Illuminate\Support\Str;
use Tests\Concerns\ActsAsOwner;
use Tests\Concerns\SendsStripeWebhooks;
use Tests\TestCase;

/** Refunds and disputes reported by Stripe become human reconciliation markers, and nothing else. */
class BillingReconciliationMarkersTest extends TestCase
{
    use ActsAsOwner, RefreshDatabase, SendsStripeWebhooks;

    private const T0 = 1_800_000_000;

    protected function setUp(): void
    {
        parent::setUp();
        $this->useWebhookSecret();
    }

    /** @return array{customer: Customer, subscription: Subscription, invoice: BillingInvoice} */
    private function paidCustomer(string $suffix, int $amount = 1899000): array
    {
        $customer = Customer::factory()->withUser()->create(['stripe_customer_id' => 'cus_'.$suffix]);
        $subscription = Subscription::factory()->for($customer)->create(['stripe_customer_id' => 'cus_'.$suffix]);
        $invoice = BillingInvoice::create([
            'stripe_invoice_id' => 'in_'.$suffix,
            'stripe_customer_id' => 'cus_'.$suffix,
            'stripe_payment_intent_id' => 'pi_'.$suffix,
            'subscription_id' => $subscription->id,
            'customer_id' => $customer->id,
            'subtotal' => $amount, 'discount_total' => 0, 'tax_total' => 0, 'total' => $amount,
            'amount_paid' => $amount, 'amount_due' => 0, 'currency' => 'HUF',
            'invoice_status' => 'paid', 'stripe_created_at' => now(), 'paid_at' => now(),
        ]);

        return compact('customer', 'subscription', 'invoice');
    }

    /** @param  array<string, mixed>  $overrides */
    private function charge(string $suffix, int $refunded, array $overrides = []): array
    {
        return $overrides + [
            'id' => 'ch_'.$suffix, 'object' => 'charge', 'amount' => 1899000, 'amount_refunded' => $refunded,
            'currency' => 'huf', 'customer' => 'cus_'.$suffix, 'payment_intent' => 'pi_'.$suffix, 'refunded' => $refunded >= 1899000,
        ];
    }

    /** @param  array<string, mixed>  $overrides */
    private function dispute(string $suffix, string $status, array $overrides = []): array
    {
        return $overrides + [
            'id' => 'dp_'.$suffix, 'object' => 'dispute', 'amount' => 1899000, 'currency' => 'huf',
            'charge' => 'ch_'.$suffix, 'payment_intent' => 'pi_'.$suffix, 'reason' => 'fraudulent', 'status' => $status,
        ];
    }

    private function fingerprint(array $paid): array
    {
        return [
            'subscription' => Subscription::find($paid['subscription']->id)->getAttributes(),
            'invoice' => BillingInvoice::find($paid['invoice']->id)->getAttributes(),
            'customer' => Customer::find($paid['customer']->id)->getAttributes(),
        ];
    }

    public function test_a_full_refund_records_one_linked_marker_and_changes_nothing_else(): void
    {
        Mail::fake();
        Queue::fake();
        $paid = $this->paidCustomer('a');
        $before = $this->fingerprint($paid);

        $this->stripeEvent('charge.refunded', $this->charge('a', 1899000), 'evt_refund_a', self::T0)->assertStatus(204);

        $marker = Marker::sole();
        $this->assertSame('refund', $marker->kind);
        $this->assertSame('ch_a', $marker->stripe_object_id);
        $this->assertSame(1899000, $marker->amount);
        $this->assertSame(1899000, $marker->charge_amount);
        $this->assertSame('HUF', $marker->currency);
        $this->assertSame('full', $marker->refundScope());
        $this->assertSame('open', $marker->status);
        $this->assertSame('evt_refund_a', $marker->stripe_event_id);
        $this->assertSame($paid['customer']->id, $marker->customer_id);
        $this->assertSame($paid['subscription']->id, $marker->subscription_id);
        $this->assertSame($paid['invoice']->id, $marker->billing_invoice_id);

        // Visibility only: no subscription, entitlement, invoice or customer change, no mail, no queued work, no invoice intent.
        $this->assertSame($before, $this->fingerprint($paid));
        $this->assertSame(0, InvoiceIntent::count());
        $this->assertSame(0, BillingEmailOutbox::count());
        Mail::assertNothingSent();
        Mail::assertNothingQueued();
        Queue::assertNothingPushed();
        $this->assertSame(1, AdminAuditEvent::where('event', 'billing_marker.recorded')->count());
    }

    public function test_a_partial_refund_is_recorded_as_partial_with_its_integer_amount(): void
    {
        $this->paidCustomer('p');
        $this->stripeEvent('charge.refunded', $this->charge('p', 500000), 'evt_refund_p', self::T0)->assertStatus(204);

        $marker = Marker::sole();
        $this->assertSame(500000, $marker->amount);
        $this->assertSame('partial', $marker->refundScope());
        $this->assertSame('5,000', $marker->money()->formattedAmount());
    }

    public function test_replaying_the_same_event_creates_no_duplicate_marker_or_audit_entry(): void
    {
        $this->paidCustomer('r');
        $this->stripeEvent('charge.refunded', $this->charge('r', 1899000), 'evt_replay', self::T0)->assertStatus(204);
        $this->stripeEvent('charge.refunded', $this->charge('r', 1899000), 'evt_replay', self::T0)->assertStatus(204);

        $this->assertSame(1, Marker::count());
        $this->assertSame(1, StripeEvent::where('stripe_event_id', 'evt_replay')->count());
        $this->assertSame(1, AdminAuditEvent::where('event', 'billing_marker.recorded')->count());
    }

    public function test_a_different_event_for_the_same_charge_updates_the_one_marker(): void
    {
        $this->paidCustomer('u');
        $this->stripeEvent('charge.refunded', $this->charge('u', 500000), 'evt_u1', self::T0)->assertStatus(204);
        $this->stripeEvent('charge.refunded', $this->charge('u', 1899000), 'evt_u2', self::T0 + 60)->assertStatus(204);

        $marker = Marker::sole();
        $this->assertSame(1899000, $marker->amount);
        $this->assertSame('full', $marker->refundScope());
        $this->assertSame('evt_u1', $marker->stripe_event_id);
        $this->assertSame('evt_u2', $marker->last_stripe_event_id);
    }

    public function test_a_late_older_refund_event_cannot_lower_or_replace_newer_state(): void
    {
        $this->paidCustomer('o');
        // The full refund is delivered first, the earlier partial one afterwards.
        $this->stripeEvent('charge.refunded', $this->charge('o', 1899000), 'evt_o_full', self::T0 + 120)->assertStatus(204);
        $this->stripeEvent('charge.refunded', $this->charge('o', 500000), 'evt_o_partial', self::T0)->assertStatus(204);

        $marker = Marker::sole();
        $this->assertSame(1899000, $marker->amount);
        $this->assertSame('evt_o_full', $marker->last_stripe_event_id);
        $this->assertSame(self::T0 + 120, $marker->last_stripe_event_at->timestamp);
        $this->assertSame('open', $marker->status);
    }

    public function test_a_dispute_created_then_closed_records_the_outcome_as_status_not_money_movement(): void
    {
        foreach (['won', 'lost'] as $outcome) {
            $paid = $this->paidCustomer($outcome);
            $before = $this->fingerprint($paid);

            $this->stripeEvent('charge.dispute.created', $this->dispute($outcome, 'needs_response'), 'evt_dc_'.$outcome, self::T0)->assertStatus(204);
            $created = Marker::where('stripe_object_id', 'dp_'.$outcome)->sole();
            $this->assertSame('needs_response', $created->external_status);
            $this->assertSame('dispute', $created->kind);
            $this->assertSame(1899000, $created->amount);
            $this->assertSame('fraudulent', $created->reason);
            $this->assertSame($paid['customer']->id, $created->customer_id);
            $this->assertSame('ch_'.$outcome, $created->stripe_charge_id);

            $this->stripeEvent('charge.dispute.closed', $this->dispute($outcome, $outcome), 'evt_dx_'.$outcome, self::T0 + 600)->assertStatus(204);
            $closed = Marker::where('stripe_object_id', 'dp_'.$outcome)->sole();
            $this->assertSame($outcome, $closed->external_status);
            $this->assertTrue($closed->disputeClosed());
            $this->assertSame(1899000, $closed->amount, 'the amount is the disputed amount, not a movement of money');
            $this->assertSame($before, $this->fingerprint($paid), 'a lost dispute changes no subscription or invoice');
        }

        $this->assertSame(2, Marker::count());
    }

    public function test_a_closed_dispute_delivered_before_its_created_event_is_not_reopened(): void
    {
        $this->paidCustomer('d');
        $this->stripeEvent('charge.dispute.closed', $this->dispute('d', 'lost'), 'evt_d_closed', self::T0 + 600)->assertStatus(204);
        $this->stripeEvent('charge.dispute.created', $this->dispute('d', 'needs_response'), 'evt_d_created', self::T0)->assertStatus(204);

        $marker = Marker::sole();
        $this->assertSame('lost', $marker->external_status);
        $this->assertSame('evt_d_closed', $marker->stripe_event_id);
        $this->assertSame('evt_d_closed', $marker->last_stripe_event_id);
    }

    public function test_a_status_change_after_the_owner_looked_reopens_the_marker(): void
    {
        $this->paidCustomer('x');
        $this->stripeEvent('charge.dispute.created', $this->dispute('x', 'needs_response'), 'evt_x1', self::T0)->assertStatus(204);
        $owner = $this->owner();
        app(ReconciliationMarkers::class)->transition(Marker::sole(), 'acknowledged', $owner);
        $this->assertSame('acknowledged', Marker::sole()->status);

        $this->stripeEvent('charge.dispute.closed', $this->dispute('x', 'lost'), 'evt_x2', self::T0 + 60)->assertStatus(204);

        $marker = Marker::sole();
        $this->assertSame('open', $marker->status);
        $this->assertNull($marker->acknowledged_at);
        $this->assertSame(1, AdminAuditEvent::where('event', 'billing_marker.updated')->count());
    }

    public function test_an_unknown_future_dispute_status_is_logged_and_not_guessed(): void
    {
        Log::spy();
        $this->paidCustomer('f');
        $this->stripeEvent('charge.dispute.created', $this->dispute('f', 'quantum_review'), 'evt_f', self::T0)->assertStatus(204);

        $marker = Marker::sole();
        $this->assertSame('unknown', $marker->external_status);
        $this->assertFalse($marker->disputeClosed());
        Log::shouldHaveReceived('warning')->withArgs(fn (string $message, array $context = []) => str_contains($message, 'not recognised') && ($context['status'] ?? null) === 'quantum_review')->once();
    }

    public function test_an_unresolvable_charge_is_recorded_without_any_links(): void
    {
        $paid = $this->paidCustomer('known');
        $this->stripeEvent('charge.refunded', $this->charge('ghost', 100000, ['customer' => 'cus_ghost', 'payment_intent' => 'pi_ghost']), 'evt_ghost', self::T0)->assertStatus(204);
        $this->stripeEvent('charge.dispute.created', $this->dispute('ghost', 'needs_response', ['payment_intent' => null]), 'evt_ghost_dp', self::T0)->assertStatus(204);

        $this->assertSame(2, Marker::count());
        foreach (Marker::all() as $marker) {
            $this->assertNull($marker->customer_id);
            $this->assertNull($marker->subscription_id);
            $this->assertNull($marker->billing_invoice_id);
        }
        $this->assertSame(0, Marker::where('customer_id', $paid['customer']->id)->count());
    }

    public function test_conflicting_identifiers_are_never_resolved_by_guessing(): void
    {
        $a = $this->paidCustomer('ca');
        $b = $this->paidCustomer('cb');

        // The payment intent belongs to A's invoice, the Stripe customer to B.
        $this->stripeEvent('charge.refunded', $this->charge('mix', 100000, ['customer' => 'cus_cb', 'payment_intent' => 'pi_ca']), 'evt_mix', self::T0)->assertStatus(204);

        $marker = Marker::sole();
        $this->assertNull($marker->customer_id);
        $this->assertNull($marker->billing_invoice_id);
        $this->assertNotSame($a['customer']->id, $b['customer']->id);
    }

    public function test_a_stripe_customer_alone_links_the_customer_but_nothing_more(): void
    {
        $paid = $this->paidCustomer('s');
        $this->stripeEvent('charge.refunded', $this->charge('early', 100000, ['customer' => 'cus_s', 'payment_intent' => 'pi_not_stored_yet']), 'evt_early', self::T0)->assertStatus(204);

        $marker = Marker::sole();
        $this->assertSame($paid['customer']->id, $marker->customer_id);
        $this->assertNull($marker->billing_invoice_id);
        $this->assertNull($marker->subscription_id);
    }

    public function test_the_signature_and_mode_checks_apply_to_the_new_events(): void
    {
        $this->paidCustomer('v');
        $this->stripeEvent('charge.refunded', $this->charge('v', 100000), 'evt_bad_sig', self::T0, 'whsec_wrong')->assertStatus(400);
        $this->stripeEvent('charge.dispute.created', $this->dispute('v', 'needs_response'), 'evt_live', self::T0, null, true)->assertStatus(400);
        $this->stripeEvent('charge.refunded', $this->charge('v', 100000), 'evt_stale_sig', self::T0, null, false, time() - 3600)->assertStatus(400);

        $this->assertSame(0, Marker::count());
    }

    public function test_the_owner_acknowledges_and_resolves_with_an_audit_entry_each(): void
    {
        $paid = $this->paidCustomer('w');
        $this->stripeEvent('charge.refunded', $this->charge('w', 1899000), 'evt_w', self::T0)->assertStatus(204);
        $marker = Marker::sole();
        $owner = $this->asOwner();

        $this->get(route('owner.billing.markers.index'))->assertOk()->assertSee('ch_w')->assertSee('Fully refunded');
        $this->get(route('owner.customers.show', $paid['customer']))->assertOk()->assertSee('ch_w');

        $this->post(route('owner.billing.markers.acknowledge', $marker))->assertRedirect();
        $marker->refresh();
        $this->assertSame('acknowledged', $marker->status);
        $this->assertSame($owner->id, $marker->acknowledged_by_user_id);
        $event = AdminAuditEvent::where('event', 'billing_marker.acknowledged')->sole();
        $this->assertSame($owner->id, $event->actor_user_id);
        $this->assertSame($marker->uuid, $event->subject_key);

        // Acknowledging twice changes nothing and records nothing.
        $this->post(route('owner.billing.markers.acknowledge', $marker))->assertRedirect();
        $this->assertSame(1, AdminAuditEvent::where('event', 'billing_marker.acknowledged')->count());

        $this->post(route('owner.billing.markers.resolve', $marker))->assertRedirect();
        $this->assertSame('resolved', $marker->refresh()->status);
        $this->assertSame(1, AdminAuditEvent::where('event', 'billing_marker.resolved')->count());

        $this->get(route('owner.billing.markers.index'))->assertOk()->assertDontSee('ch_w');
        $this->get(route('owner.billing.markers.index', ['status' => 'resolved']))->assertOk()->assertSee('ch_w');
    }

    public function test_the_open_count_is_shown_on_the_dashboard_and_the_billing_area(): void
    {
        $this->paidCustomer('m');
        $this->paidCustomer('n');
        $this->stripeEvent('charge.refunded', $this->charge('m', 100000), 'evt_m', self::T0)->assertStatus(204);
        $this->stripeEvent('charge.dispute.created', $this->dispute('n', 'needs_response'), 'evt_n', self::T0)->assertStatus(204);
        $this->asOwner();

        $this->assertSame(2, app(BusinessMetrics::class)->all()['open_billing_markers']);
        $this->get(route('owner.dashboard'))->assertOk()->assertSee('data-metric="open_billing_markers"', false);
        $this->get(route('owner.billing.invoice-intents.index'))->assertOk()->assertSee('2 open');

        app(ReconciliationMarkers::class)->transition(Marker::where('stripe_object_id', 'ch_m')->sole(), 'acknowledged', User::where('role', User::ROLE_OWNER)->first());
        $this->assertSame(1, app(BusinessMetrics::class)->all()['open_billing_markers']);
    }

    public function test_markers_are_tenant_bound_and_other_customers_pages_never_show_them(): void
    {
        $a = $this->paidCustomer('ta');
        $b = $this->paidCustomer('tb');
        $this->stripeEvent('charge.refunded', $this->charge('ta', 1899000), 'evt_ta', self::T0)->assertStatus(204);

        $this->assertSame($a['customer']->id, Marker::sole()->customer_id);
        $this->asOwner();
        $this->get(route('owner.customers.show', $a['customer']))->assertOk()->assertSee('ch_ta');
        $this->get(route('owner.customers.show', $b['customer']))->assertOk()->assertDontSee('ch_ta')->assertDontSee('data-marker', false);
    }

    public function test_customers_never_see_markers_in_the_portal_or_the_owner_area(): void
    {
        $a = $this->paidCustomer('ca1');
        $b = $this->paidCustomer('cb1');
        $this->stripeEvent('charge.refunded', $this->charge('ca1', 1899000), 'evt_ca1', self::T0)->assertStatus(204);
        $this->stripeEvent('charge.dispute.created', $this->dispute('ca1', 'needs_response'), 'evt_ca1_dp', self::T0)->assertStatus(204);
        $marker = Marker::first();

        foreach ([$a, $b] as $paid) {
            $this->actingAs($paid['customer']->user);
            foreach (['account.dashboard', 'account.subscription'] as $routeName) {
                $response = $this->get(route($routeName));
                $response->assertOk();
                foreach (['ch_ca1', 'dp_ca1', 'billing_marker', 'data-marker', 'Refunds and disputes', 'dispute', $marker->uuid] as $needle) {
                    $response->assertDontSee($needle, false);
                }
            }
        }

        // The Owner routes are not reachable with a customer (or operator) login.
        $this->actingAs($a['customer']->user, 'owner')->get(route('owner.billing.markers.index'))->assertRedirect(route('owner.login'));
        $this->actingAs($a['customer']->user, 'owner')->get(route('owner.billing.revenue-watch'))->assertRedirect(route('owner.login'));
        $this->actingAs($a['customer']->user, 'owner')->post(route('owner.billing.markers.resolve', $marker))->assertRedirect(route('owner.login'));
        $operator = User::factory()->operator()->create();
        $this->actingAs($operator, 'owner')->post(route('owner.billing.markers.acknowledge', $marker))->assertRedirect(route('owner.login'));
        $this->assertSame('open', $marker->refresh()->status);
    }

    public function test_every_new_owner_route_names_an_ability(): void
    {
        foreach (['billing.markers.index', 'billing.markers.acknowledge', 'billing.markers.resolve', 'billing.revenue-watch'] as $name) {
            $route = app('router')->getRoutes()->getByName('owner.'.$name);
            $this->assertContains('can:owner.billing.invoices.view', $route->gatherMiddleware(), $name);
        }
    }

    public function test_the_production_owner_gate_opens_the_marker_routes_only_by_name(): void
    {
        // Closed by default and for every surface and mutation that is not named for them.
        $surfaces = new ProductionOwnerSurfaces;
        $uuid = (string) Str::uuid();
        foreach ([ProductionOwnerSurfaces::DEFAULT, ['dashboard', 'customers_read', 'websites_read', 'operators_read', 'pricing_read', 'coupons_read', 'offers_read', 'content_read', 'seo_read', 'system_read']] as $configured) {
            config(['marketing_release.production_owner_surfaces' => $configured]);
            $this->assertFalse($surfaces->allowsRead('/owner/billing/markers'));
        }
        config(['marketing_release.production_owner_surfaces' => ['dashboard', 'billing_read']]);
        $this->assertTrue($surfaces->allowsRead('/owner/billing/markers'));
        $this->assertFalse($surfaces->allowsRead("/owner/billing/markers/{$uuid}"), 'no marker detail page exists, and none is opened');
        $this->assertFalse($surfaces->allowsRead("/owner/billing/markers/{$uuid}/resolve"));

        $owners = [];
        foreach (ProductionOwnerMutations::MUTATIONS as $name => $methods) {
            foreach ($methods as $patterns) {
                foreach ($patterns as $pattern) {
                    if (preg_match($pattern, "/owner/billing/markers/{$uuid}/resolve") === 1 || preg_match($pattern, "/owner/billing/markers/{$uuid}/acknowledge") === 1) {
                        $owners[] = $name;
                    }
                }
            }
        }
        $this->assertSame(['billing_markers_manage', 'billing_markers_manage'], $owners, 'only billing_markers_manage opens acknowledge and resolve');
    }
}
