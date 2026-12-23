<?php

namespace App\Checkout;

use RuntimeException;

/** The order cannot go on for this buyer. Carries a form field and a fixed text key, never what the buyer entered. */
final class BuyerNotEligible extends RuntimeException
{
    public function __construct(public readonly string $field, public readonly string $reason)
    {
        parent::__construct('Checkout refused: '.$reason);
    }

    public function customerMessage(): string
    {
        return __('checkout.errors.'.$this->reason);
    }
}
