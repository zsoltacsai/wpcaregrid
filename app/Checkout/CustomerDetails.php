<?php

namespace App\Checkout;

/** Validated identity details persisted on the CheckoutIntent before redirecting to Stripe. */
final readonly class CustomerDetails
{
    /** @param  array<string, string|null>|null  $billingAddress */
    public function __construct(
        public string $email,
        public string $firstName,
        public string $lastName,
        public string $country,
        public string $customerType = 'individual',
        public ?string $companyName = null,
        public ?string $taxId = null,
        public ?array $billingAddress = null,
        public bool $businessDeclared = false,
        public ?int $vatValidationId = null,
    ) {}

    /** The same buyer with the outcome of ForeignBuyerCheck. */
    public function checked(bool $businessDeclared, ?int $vatValidationId): self
    {
        return new self($this->email, $this->firstName, $this->lastName, $this->country, $this->customerType, $this->companyName,
            $this->taxId, $this->billingAddress, $businessDeclared, $vatValidationId);
    }
}
