<?php

namespace App\Billing;

use App\Invoicing\InvoiceIntentWorkflow;
use App\Models\BillingReconciliationMarker as Marker;
use App\Models\RecoveryOffer;
use Illuminate\Database\Eloquent\Builder;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Log;
use Throwable;

/**
 * Finds the invoice of a refund or dispute that the webhook could not link: Stripe's invoice events do not
 * name the payment intent, so it is asked from Stripe afterwards. The marker itself is recorded by the
 * webhook at once and never waits for this. Read-only towards Stripe; nothing is guessed.
 */
final class LinkReconciliationMarkers
{
    /** After this a marker stays as it is; the Owner finds the payment in Stripe. */
    public const DAYS = 7;

    public function __construct(
        private readonly InvoicePaymentReader $payments,
        private readonly ReconciliationMarkers $markers,
        private readonly InvoiceIntentWorkflow $invoiceIntents,
    ) {}

    /** @return array{checked: int, linked: int, failed: int} */
    public function run(int $limit = 100): array
    {
        $result = ['checked' => 0, 'linked' => 0, 'failed' => 0];

        $markers = Marker::query()
            ->whereNull('billing_invoice_id')
            ->whereNotNull('stripe_payment_intent_id')
            ->where('created_at', '>', now()->subDays(self::DAYS))
            // The payment of a recovery offer has no invoice; its marker is complete with the customer.
            ->where(fn (Builder $query) => $query->whereNull('customer_id')
                ->orWhereNotIn('stripe_payment_intent_id', RecoveryOffer::query()->whereNotNull('stripe_payment_intent_id')->select('stripe_payment_intent_id')))
            ->orderByDesc('id')
            ->limit(max(1, $limit))
            ->get();

        foreach ($markers as $marker) {
            $result['checked']++;
            try {
                if ($this->link($marker)) {
                    $result['linked']++;
                }
            } catch (Throwable $exception) {
                $result['failed']++;
                Log::warning('The invoice of a Stripe refund/dispute could not be looked up.', [
                    'marker' => $marker->uuid,
                    'exception' => $exception::class,
                ]);
            }
        }

        return $result;
    }

    private function link(Marker $marker): bool
    {
        $offer = RecoveryOffer::query()->where('stripe_payment_intent_id', $marker->stripe_payment_intent_id)->first();
        if ($offer) {
            return $this->markers->linkToOffer($marker->id, $offer);
        }

        $invoices = $this->payments->invoicesPaidBy($marker->stripe_payment_intent_id);
        if (count($invoices) !== 1) {
            return false;
        }

        // Retried as a whole: an invoice event of the same customer locks these rows in another order.
        return DB::transaction(function () use ($marker, $invoices): bool {
            if (! $this->markers->linkToInvoice($marker->id, $invoices[0])) {
                return false;
            }
            if ($marker->isRefund()) {
                // The refund event could not find the invoice either; the same human review as when it can.
                $this->invoiceIntents->markRefundReviewRequired($marker->stripe_payment_intent_id, null, $marker->fresh()->billing_invoice_id);
            }

            return true;
        }, attempts: 3);
    }
}
