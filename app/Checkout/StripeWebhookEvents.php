<?php

namespace App\Checkout;

/**
 * The one list of Stripe webhook events. StripeWebhookHandler's retry policy reads handled();
 * `stripe:webhook-endpoint` compares subscribed() with the endpoint registered in Stripe. A test
 * proves that every event the handler dispatches is listed here and vice versa.
 */
final class StripeWebhookEvents
{
    /** Events the Stripe endpoint must be subscribed to (docs/STRIPE_TEST_MODE.md, "Webhook events"). */
    public const SUBSCRIBED = [
        'checkout.session.completed',
        'checkout.session.async_payment_succeeded',
        'checkout.session.async_payment_failed',
        'checkout.session.expired',
        'customer.subscription.created',
        'customer.subscription.updated',
        'customer.subscription.deleted',
        'invoice.paid',
        'invoice.payment_failed',
        'charge.refunded',
        'charge.dispute.created',
        'charge.dispute.closed',
    ];

    /** Handled when delivered, but subscribing is optional: never required, never reported as surplus. */
    public const OPTIONAL = [
        'invoice.finalized',
    ];

    /** @return list<string> */
    public static function subscribed(): array
    {
        return self::SUBSCRIBED;
    }

    /** @return list<string> */
    public static function optional(): array
    {
        return self::OPTIONAL;
    }

    /** @return list<string> Every event type the handler acts on. */
    public static function handled(): array
    {
        return [...self::SUBSCRIBED, ...self::OPTIONAL];
    }
}
