<?php

namespace App\Billing\WebhookEndpoints;

use RuntimeException;

/** A failed Stripe call reduced to a fixed code (authentication, permission, rate_limited, invalid_request, api_connection, api_error). Stripe's message can quote a key and is dropped. */
final class WebhookEndpointException extends RuntimeException
{
    public function __construct(public readonly string $reason)
    {
        parent::__construct($reason);
    }
}
