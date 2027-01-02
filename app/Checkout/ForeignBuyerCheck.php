<?php

namespace App\Checkout;

use App\Models\Customer;
use App\Models\VatValidation;
use App\Release\BuyerEligibility;
use App\Support\Sender;
use App\Tax\SwissUid;
use App\Tax\Vat\VatNumberNormalization;
use App\Tax\Vat\VatNumberValidator;
use App\Tax\Vat\VatValidationStatus;
use Illuminate\Support\Facades\RateLimiter;
use InvalidArgumentException;

/**
 * A company from abroad must say that the order is for its business and give an identifier. Private buyers are accepted from the countries
 * BuyerEligibility names, without either. An EU VAT number is confirmed by VIES here, before anything is reserved or created at Stripe. No answer from VIES is not a yes and not a no: the order waits.
 */
final class ForeignBuyerCheck
{
    public function __construct(
        private readonly BuyerEligibility $eligibility,
        private readonly VatNumberNormalization $normalization,
        private readonly VatNumberValidator $validator,
    ) {}

    /**
     * @return CustomerDetails with the evidence of the check
     *
     * @throws BuyerNotEligible
     * @throws BillingIdentityIncomplete when a signed-in customer has no identifier on file
     */
    public function handle(CustomerDetails $customer, ?Customer $account): CustomerDetails
    {
        // The order and the invoice name one country: a signed-in customer changes it in the profile, not in the order form.
        if ($this->eligibility->applies() && filled($account?->country_code) && strtoupper($account->country_code) !== strtoupper($customer->country)) {
            throw new BuyerNotEligible('country', 'country_differs_from_profile');
        }
        $private = $customer->customerType !== 'company';
        if (! $this->eligibility->bindsCompanies($customer->country) || ($private && ! $this->eligibility->companiesOnly($customer->country))) {
            return $customer->checked(businessDeclared: false, vatValidationId: null);
        }
        if ($private) {
            throw new BuyerNotEligible($account ? 'country' : 'customer_type', 'foreign_companies_only');
        }
        if (! $customer->businessDeclared) {
            throw new BuyerNotEligible('business_purpose', 'business_purpose_required');
        }
        if (! filled($customer->taxId) && $account) {
            throw new BillingIdentityIncomplete(['tax_id']);
        }
        if (! filled($customer->taxId)) {
            throw new BuyerNotEligible('tax_id', 'business_tax_id_required');
        }
        if ($this->eligibility->needsSwissUid($customer->country)) {
            if (SwissUid::normalize($customer->taxId) === null) {
                throw new BuyerNotEligible('tax_id', 'swiss_uid_invalid');
            }

            return $customer->checked(businessDeclared: true, vatValidationId: null);
        }
        if (! $this->eligibility->needsVatNumber($customer->country)) {
            throw new BuyerNotEligible('country', 'market_not_available');
        }

        return $customer->checked(businessDeclared: true, vatValidationId: $this->confirmedVatNumber($customer));
    }

    private function confirmedVatNumber(CustomerDetails $customer): int
    {
        try {
            $vat = $this->normalization->normalize($customer->country, (string) $customer->taxId);
        } catch (InvalidArgumentException) {
            throw new BuyerNotEligible('tax_id', 'vat_number_invalid');
        }

        // Only a direct answer of VIES counts: it carries the name and address that belong to the number. A check made for a customer's own
        // billing identity was compared with that customer's name, so it is not evidence for this order.
        $recent = VatValidation::query()->where('vat_identifier_hash', $vat->fingerprint)->where('status', VatValidationStatus::Valid)
            ->whereNull('customer_billing_identity_id')->where('message_code', 'provider_result')->where('checked_at', '>=', now()->subMinutes((int) config('foreign_sales.vies_reuse_minutes')))
            ->latest('id')->value('id');
        if ($recent !== null) {
            return $recent;
        }

        // First each visitor, so that a few cannot use up the questions of everyone; then all together: a slow VIES must not hold every worker.
        if (! RateLimiter::attempt('vies:checkout:'.Sender::key(request()->ip()), (int) config('foreign_sales.vies_per_visitor'), fn () => true, 600)
            || ! RateLimiter::attempt('vies:checkout', (int) config('foreign_sales.vies_per_minute'), fn () => true)) {
            throw new BuyerNotEligible('tax_id', 'vat_check_unavailable');
        }

        $result = $this->validator->validate($customer->country, (string) $customer->taxId, forceRefresh: true);

        return match ($result->status) {
            VatValidationStatus::Valid => $result->evidenceId,
            VatValidationStatus::Invalid, VatValidationStatus::Malformed => throw new BuyerNotEligible('tax_id', 'vat_number_invalid'),
            default => throw new BuyerNotEligible('tax_id', 'vat_check_unavailable'),
        };
    }
}
