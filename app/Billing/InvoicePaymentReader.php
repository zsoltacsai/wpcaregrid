<?php

namespace App\Billing;

/** Which Stripe invoices a payment intent paid. The pinned API no longer names the payment intent on the invoice itself. */
interface InvoicePaymentReader
{
    /** @return list<string> Distinct Stripe invoice IDs; two at most, which already means "ambiguous". */
    public function invoicesPaidBy(string $paymentIntentId): array;
}
