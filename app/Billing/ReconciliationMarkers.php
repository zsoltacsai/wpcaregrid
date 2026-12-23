<?php

namespace App\Billing;

use App\Models\BillingInvoice;
use App\Models\BillingReconciliationMarker as Marker;
use App\Models\Customer;
use App\Models\RecoveryOffer;
use App\Models\User;
use App\Owner\AdminAudit;
use Illuminate\Database\UniqueConstraintViolationException;
use Illuminate\Support\Carbon;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Log;

/**
 * Records Stripe refunds and disputes as human reconciliation markers
 * (docs/BILLING_RECONCILIATION_MARKERS.md).
 *
 * Visibility only. It never touches a subscription, entitlement, invoice
 * amount or status, invoice intent or customer e-mail (linkToInvoice only
 * stores the payment intent on the invoice), and it never decides what a refund or
 * dispute means commercially. Called from StripeWebhookHandler inside the
 * transaction that also records the Stripe event ID, so a replay is skipped
 * before it reaches here; the unique (kind, object) key is the second guard.
 *
 * Delivery order is not assumed: refund amounts only grow (Stripe's
 * amount_refunded is cumulative, the larger value wins), a closed dispute is
 * never reopened by a late "created" event, and an older event never
 * overwrites newer state.
 */
final class ReconciliationMarkers
{
    /** charge.refunded: one marker per charge, amount = cumulative amount refunded. */
    public function refund(object $charge, string $eventId, int $eventCreated): ?Marker
    {
        $chargeId = $this->stringId($charge->id ?? null);
        if ($chargeId === null) {
            Log::warning('Stripe refund event without a charge ID; no marker recorded.', ['event_id' => $eventId]);

            return null;
        }

        return $this->upsert(Marker::KIND_REFUND, $chargeId, [
            'stripe_charge_id' => $chargeId,
            'stripe_payment_intent_id' => $this->stringId($charge->payment_intent ?? null),
            'amount' => $this->minorAmount($charge->amount_refunded ?? null),
            'charge_amount' => $this->minorAmount($charge->amount ?? null),
            'currency' => $this->currency($charge->currency ?? null),
            'external_status' => null,
            'reason' => null,
        ], $this->stringId($charge->customer ?? null), $eventId, $eventCreated, closing: false);
    }

    /** charge.dispute.created / charge.dispute.closed: one marker per dispute; the Stripe status is stored as reported. */
    public function dispute(object $dispute, string $eventType, string $eventId, int $eventCreated): ?Marker
    {
        $disputeId = $this->stringId($dispute->id ?? null);
        if ($disputeId === null) {
            Log::warning('Stripe dispute event without a dispute ID; no marker recorded.', ['event_id' => $eventId]);

            return null;
        }

        $status = $dispute->status ?? null;
        if (is_string($status) && in_array($status, Marker::DISPUTE_STATUSES, true)) {
            $externalStatus = $status;
        } else {
            $externalStatus = Marker::UNKNOWN_STATUS;
            Log::warning('Stripe dispute status not recognised; recorded as unknown.', [
                'dispute' => $disputeId,
                'event_id' => $eventId,
                'status' => is_string($status) ? preg_replace('/[^a-z0-9_]/i', '?', mb_substr($status, 0, 40)) : null,
            ]);
        }

        $reason = $dispute->reason ?? null;

        return $this->upsert(Marker::KIND_DISPUTE, $disputeId, [
            'stripe_charge_id' => $this->stringId($dispute->charge ?? null),
            'stripe_payment_intent_id' => $this->stringId($dispute->payment_intent ?? null),
            'amount' => $this->minorAmount($dispute->amount ?? null),
            'charge_amount' => null,
            'currency' => $this->currency($dispute->currency ?? null),
            'external_status' => $externalStatus,
            'reason' => is_string($reason) && preg_match('/^[a-z_]{1,48}$/', $reason) ? $reason : null,
        ], null, $eventId, $eventCreated, closing: $eventType === 'charge.dispute.closed' || in_array($externalStatus, Marker::DISPUTE_CLOSED_STATUSES, true));
    }

    /**
     * Owner workflow: open → acknowledged → resolved (or straight to resolved).
     * Returns false when the marker is already in that state or a later one.
     */
    public function transition(Marker $marker, string $to, User $owner): bool
    {
        return DB::transaction(function () use ($marker, $to, $owner): bool {
            $locked = Marker::query()->lockForUpdate()->findOrFail($marker->id);

            $allowed = match ($to) {
                Marker::STATUS_ACKNOWLEDGED => $locked->status === Marker::STATUS_OPEN,
                Marker::STATUS_RESOLVED => $locked->status !== Marker::STATUS_RESOLVED,
                default => false,
            };
            if (! $allowed) {
                return false;
            }

            if ($to === Marker::STATUS_ACKNOWLEDGED) {
                $locked->fill(['status' => $to, 'acknowledged_at' => now(), 'acknowledged_by_user_id' => $owner->id]);
            } else {
                $locked->fill(['status' => $to, 'resolved_at' => now(), 'resolved_by_user_id' => $owner->id]);
            }
            $locked->save();

            AdminAudit::record($owner, $to === Marker::STATUS_ACKNOWLEDGED ? 'billing_marker.acknowledged' : 'billing_marker.resolved', 'billing_marker', $locked->uuid, [
                'kind' => $locked->kind,
                'customer_linked' => $locked->customer_id !== null,
            ]);

            return true;
        });
    }

    /**
     * Links a marker to the invoice Stripe names for its payment (LinkReconciliationMarkers). It must not
     * contradict the marker's customer; the Owner workflow status does not change. False when nothing was linked.
     */
    public function linkToInvoice(int $markerId, string $stripeInvoiceId): bool
    {
        return DB::transaction(function () use ($markerId, $stripeInvoiceId): bool {
            $marker = Marker::query()->lockForUpdate()->find($markerId);
            $invoice = BillingInvoice::query()->where('stripe_invoice_id', $stripeInvoiceId)->lockForUpdate()->first();
            if (! $marker || ! $invoice || $marker->billing_invoice_id !== null) {
                return false;
            }

            $links = $this->linksOf($invoice, $marker->customer_id, $marker->customer?->stripe_customer_id);
            // No customer yet (its subscription event is still on the way), or a conflict: the next run tries again.
            if ($links['billing_invoice_id'] === null || $links['customer_id'] === null) {
                return false;
            }

            if ($invoice->stripe_payment_intent_id === null) {
                $invoice->forceFill(['stripe_payment_intent_id' => $marker->stripe_payment_intent_id])->save();
            }
            $this->saveLinks($marker, $links);

            return true;
        });
    }

    /** The customer of a recovery offer whose payment event arrived after the refund or dispute. */
    public function linkToOffer(int $markerId, RecoveryOffer $offer): bool
    {
        return DB::transaction(function () use ($markerId, $offer): bool {
            $marker = Marker::query()->lockForUpdate()->find($markerId);
            if (! $marker || $marker->customer_id !== null || $marker->billing_invoice_id !== null) {
                return false;
            }
            $this->saveLinks($marker, ['customer_id' => $offer->customer_id]);

            return true;
        });
    }

    /** @param  array<string, int|null>  $links */
    private function saveLinks(Marker $marker, array $links): void
    {
        $marker->fill($links)->save();

        AdminAudit::record(null, 'billing_marker.linked', 'billing_marker', $marker->uuid, [
            'kind' => $marker->kind,
            'customer_linked' => $marker->customer_id !== null,
        ]);
    }

    /** @param  array<string, mixed>  $facts */
    private function upsert(string $kind, string $objectId, array $facts, ?string $stripeCustomerId, string $eventId, int $eventCreated, bool $closing): ?Marker
    {
        $eventAt = Carbon::createFromTimestamp($eventCreated);
        $links = $this->links($facts['stripe_payment_intent_id'] ?? null, $stripeCustomerId);

        $marker = Marker::query()->where('kind', $kind)->where('stripe_object_id', $objectId)->lockForUpdate()->first();

        if (! $marker) {
            try {
                // A savepoint, so a concurrent insert of the same object does not abort the webhook transaction.
                $marker = DB::transaction(fn () => Marker::create([
                    ...$facts,
                    ...$links,
                    'kind' => $kind,
                    'stripe_object_id' => $objectId,
                    'status' => Marker::STATUS_OPEN,
                    'stripe_event_id' => $eventId,
                    'last_stripe_event_id' => $eventId,
                    'last_stripe_event_at' => $eventAt,
                ]));
            } catch (UniqueConstraintViolationException) {
                $marker = Marker::query()->where('kind', $kind)->where('stripe_object_id', $objectId)->lockForUpdate()->firstOrFail();

                return $this->apply($marker, $facts, $links, $eventId, $eventAt, $closing);
            }

            AdminAudit::record(null, 'billing_marker.recorded', 'billing_marker', $marker->uuid, [
                'kind' => $kind,
                'customer_linked' => $marker->customer_id !== null,
                'stripe_event_id' => $eventId,
            ]);

            return $marker;
        }

        return $this->apply($marker, $facts, $links, $eventId, $eventAt, $closing);
    }

    /**
     * @param  array<string, mixed>  $facts
     * @param  array<string, int|null>  $links
     */
    private function apply(Marker $marker, array $facts, array $links, string $eventId, Carbon $eventAt, bool $closing): Marker
    {
        $stale = $marker->last_stripe_event_at !== null && $eventAt->lt($marker->last_stripe_event_at);
        $before = [$marker->amount, $marker->external_status];

        // Identifiers and links only ever fill gaps; a stored value is never replaced by a later guess.
        foreach (['stripe_charge_id', 'stripe_payment_intent_id', 'currency', 'charge_amount'] as $field) {
            if ($marker->{$field} === null && ($facts[$field] ?? null) !== null) {
                $marker->{$field} = $facts[$field];
            }
        }
        if ($marker->customer_id === null && $marker->billing_invoice_id === null) {
            foreach ($links as $field => $value) {
                $marker->{$field} = $value;
            }
        }

        if ($marker->isRefund()) {
            // Cumulative and monotonic: order-independent, so even a stale event may raise it, never lower it.
            if (is_int($facts['amount'] ?? null) && $facts['amount'] > (int) $marker->amount) {
                $marker->amount = $facts['amount'];
            }
        } elseif (! ($marker->disputeClosed() && ! $closing) && (! $stale || $closing)) {
            // A closed dispute ignores a late "created"; otherwise newer (or closing) events win.
            $marker->external_status = $facts['external_status'];
            if (is_int($facts['amount'] ?? null)) {
                $marker->amount = $facts['amount'];
            }
            if (($facts['reason'] ?? null) !== null) {
                $marker->reason = $facts['reason'];
            }
        }

        if (! $stale) {
            $marker->last_stripe_event_id = $eventId;
            $marker->last_stripe_event_at = $eventAt;
        }

        $changed = [$marker->amount, $marker->external_status] !== $before;
        $reopened = false;
        if ($changed && $marker->status !== Marker::STATUS_OPEN) {
            // New facts after the Owner looked at it: back to open, so the change is seen.
            $marker->fill([
                'status' => Marker::STATUS_OPEN,
                'acknowledged_at' => null, 'acknowledged_by_user_id' => null,
                'resolved_at' => null, 'resolved_by_user_id' => null,
            ]);
            $reopened = true;
        }

        if ($marker->isDirty()) {
            $marker->save();
        }

        if ($changed) {
            AdminAudit::record(null, 'billing_marker.updated', 'billing_marker', $marker->uuid, [
                'kind' => $marker->kind,
                'reopened' => $reopened,
                'stripe_event_id' => $eventId,
            ]);
        }

        return $marker;
    }

    /**
     * Customer, subscription and invoice only when Stripe's identifiers resolve unambiguously and agree.
     * Anything else (no payment intent, no stored invoice yet, two candidates, a conflict) stays unlinked.
     *
     * @return array{customer_id: int|null, subscription_id: int|null, billing_invoice_id: int|null}
     */
    private function links(?string $paymentIntentId, ?string $stripeCustomerId): array
    {
        $none = ['customer_id' => null, 'subscription_id' => null, 'billing_invoice_id' => null];

        $invoice = null;
        if ($paymentIntentId !== null) {
            $candidates = BillingInvoice::query()->where('stripe_payment_intent_id', $paymentIntentId)->limit(2)->get();
            if ($candidates->count() > 1) {
                return $none;
            }
            $invoice = $candidates->first();
        }

        $byStripe = $stripeCustomerId !== null
            ? Customer::query()->where('stripe_customer_id', $stripeCustomerId)->value('id')
            : null;

        if (! $invoice) {
            // A one-off recovery offer is paid without an invoice; the offer knows its customer.
            $byOffer = $paymentIntentId !== null
                ? RecoveryOffer::query()->where('stripe_payment_intent_id', $paymentIntentId)->value('customer_id')
                : null;
            if ($byOffer !== null && $byStripe !== null && (int) $byOffer !== (int) $byStripe) {
                Log::warning('Stripe refund/dispute resolves to conflicting customers; marker left unlinked.');

                return $none;
            }

            return ['customer_id' => $byStripe ?? $byOffer] + $none;
        }

        return $this->linksOf($invoice, $byStripe, $stripeCustomerId);
    }

    /** @return array{customer_id: int|null, subscription_id: int|null, billing_invoice_id: int|null} */
    private function linksOf(BillingInvoice $invoice, ?int $byStripe, ?string $stripeCustomerId): array
    {
        $invoiceCustomer = $invoice->customer_id ?? $invoice->subscription?->customer_id;
        $conflict = ($invoiceCustomer !== null && $byStripe !== null && (int) $invoiceCustomer !== (int) $byStripe)
            || ($stripeCustomerId !== null && $invoice->stripe_customer_id !== null && $invoice->stripe_customer_id !== $stripeCustomerId)
            || ($invoice->subscription?->customer_id !== null && $invoice->customer_id !== null && $invoice->subscription->customer_id !== $invoice->customer_id);
        if ($conflict) {
            Log::warning('Stripe refund/dispute resolves to conflicting customers; marker left unlinked.', ['invoice' => $invoice->stripe_invoice_id]);

            return ['customer_id' => null, 'subscription_id' => null, 'billing_invoice_id' => null];
        }

        return [
            'customer_id' => $invoiceCustomer ?? $byStripe,
            'subscription_id' => $invoice->subscription_id,
            'billing_invoice_id' => $invoice->id,
        ];
    }

    private function stringId(mixed $value): ?string
    {
        if (is_object($value)) {
            $value = $value->id ?? null;
        }

        return is_string($value) && $value !== '' && strlen($value) <= 255 ? $value : null;
    }

    private function minorAmount(mixed $value): ?int
    {
        return is_int($value) && $value >= 0 ? $value : null;
    }

    private function currency(mixed $value): ?string
    {
        return is_string($value) && preg_match('/^[A-Za-z]{3}$/', $value) ? strtoupper($value) : null;
    }
}
