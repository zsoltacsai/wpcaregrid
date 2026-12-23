<?php

namespace App\Billing;

use RuntimeException;

final class StripeApiInvoicePaymentReader implements InvoicePaymentReader
{
    public function __construct(private readonly ?string $secret, private readonly bool $allowLiveMode = false) {}

    public function invoicesPaidBy(string $paymentIntentId): array
    {
        if (! $this->secret) {
            throw new RuntimeException('Stripe is not configured.');
        }
        if (str_starts_with($this->secret, 'sk_live_') && ! $this->allowLiveMode) {
            throw new RuntimeException('Stripe live mode is disabled.');
        }
        if (! str_starts_with($this->secret, 'sk_test_') && ! str_starts_with($this->secret, 'sk_live_')) {
            throw new RuntimeException('Stripe key mode is not recognised.');
        }
        if (! preg_match('/^pi_[A-Za-z0-9_]+$/', $paymentIntentId)) {
            throw new RuntimeException('Stripe payment intent identity is invalid.');
        }

        // No status filter: a refunded or disputed payment was paid, whatever its record says now.
        $payments = StripeClientFactory::make($this->secret)->invoicePayments->all([
            'payment' => ['type' => 'payment_intent', 'payment_intent' => $paymentIntentId],
            'limit' => 10,
        ]);

        $invoices = [];
        foreach ($payments->data as $payment) {
            $invoice = $payment->invoice ?? null;
            $id = is_object($invoice) ? ($invoice->id ?? null) : $invoice;
            if (is_string($id) && $id !== '') {
                $invoices[$id] = $id;
            }
        }

        return array_slice(array_values($invoices), 0, 2);
    }
}
