<?php

namespace App\Checkout;

use App\Legal\LegalDocumentCatalog;
use App\Localization\Locales;
use App\Models\CheckoutIntent;
use App\Models\Customer;
use App\Models\LegalDocumentVersion;
use App\Models\Promotion;
use App\Models\Subscription;
use App\Models\User;
use App\Pricing\Exceptions\PricingException;
use App\Pricing\PriceSelection;
use App\Pricing\PricingCatalog;
use App\Rules\PublicWebsiteUrl;
use App\Tax\BillingIdentityCompleteness;
use App\Websites\NormalizeWebsiteUrl;
use App\Websites\ReattachWebsite;
use App\Websites\WebsitePurchaseTarget;
use Illuminate\Database\UniqueConstraintViolationException;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Validator;
use Illuminate\Validation\ValidationException;

/**
 * Resolve the price on the server, record the intent, then create the
 * Stripe Checkout Session for it.
 */
final class StartCheckout
{
    /** How long a repeated submit may reuse an open session. */
    private const REUSE_WINDOW_MINUTES = 30;

    public function __construct(
        private readonly PricingCatalog $catalog,
        private readonly CheckoutGateway $gateway,
        private readonly PromotionReservations $reservations,
        private readonly CheckoutOfferResolver $offers,
        private readonly BillingIdentityCompleteness $billingIdentity,
        private readonly NormalizeWebsiteUrl $normalizeWebsiteUrl,
        private readonly ForeignBuyerCheck $foreignBuyer,
    ) {}

    /**
     * @param  Customer|null  $account  The logged-in customer, if any (from the session, never from input).
     *
     * @throws PricingException when the selection cannot be sold to this country
     * @throws PromotionRejected when the code is unknown or not valid for the price
     * @throws BuyerNotEligible when this kind of buyer cannot order from this country
     * @throws CheckoutUnavailable when Stripe cannot be used
     */
    public function handle(PriceSelection $selection, CustomerDetails $customer, ?string $promotionCode, string $browserSessionId, ?Customer $account = null, ?string $currency = null, ?LegalDocumentVersion $legalDocument = null, bool $legalAccepted = false, ?WebsitePurchaseTarget $websiteTarget = null, bool $earlyStart = false, ?LegalDocumentVersion $dpaDocument = null): CheckoutIntent
    {
        if ($websiteTarget && (! $account || $websiteTarget->type !== $selection->productType
            || ($this->normalizeWebsiteUrl)($websiteTarget->url) !== $websiteTarget->url
            || Validator::make(['url' => $websiteTarget->url], ['url' => ['required', 'string', 'max:255', 'url:http,https', new PublicWebsiteUrl]])->fails())) {
            throw ValidationException::withMessages(['website' => __('account.websites.checkout_target_invalid')]);
        }
        if ($websiteTarget && $account->websites()->where('url', $websiteTarget->url)->where(ReattachWebsite::whereOccupied(...))->exists()) {
            throw ValidationException::withMessages(['website' => __('account.websites.duplicate')]);
        }
        $required = app(LegalDocumentCatalog::class)->requiredAtCheckout(app()->getLocale());
        foreach (['terms' => $legalDocument, 'dpa' => $dpaDocument] as $prefix => $submitted) {
            $current = $required[$prefix] ?? null;
            if ($current && (! $legalAccepted || $submitted?->id !== $current->id
                || ! hash_equals((string) $current->content_sha256, (string) $submitted->content_sha256))) {
                throw ValidationException::withMessages(['terms_accepted' => __('checkout.legal.changed')]);
            }
            if (! $current && $submitted !== null) {
                throw ValidationException::withMessages([$prefix.'_document_uuid' => __('checkout.legal.changed')]);
            }
        }
        // A logged-in customer buys for their own account and email.
        if ($account) {
            $customer = new CustomerDetails(
                email: $account->email,
                firstName: $account->first_name,
                lastName: $account->last_name,
                country: $customer->country,
                customerType: $account->customer_type ?? 'individual',
                companyName: $account->company_name,
                taxId: $account->taxIdentifier(),
                billingAddress: $account->billing_address,
                businessDeclared: $customer->businessDeclared,
            );
        }
        $missingIdentity = $this->billingIdentity->missingForCheckoutDetails([
            'first_name' => $customer->firstName,
            'last_name' => $customer->lastName,
            'customer_type' => $customer->customerType,
            'company_name' => $customer->companyName,
            'country' => $customer->country,
            'address_line1' => $customer->billingAddress['line1'] ?? null,
            'postal_code' => $customer->billingAddress['postal_code'] ?? null,
            'city' => $customer->billingAddress['city'] ?? null,
        ]);
        if ($missingIdentity !== []) {
            throw new BillingIdentityIncomplete($missingIdentity);
        }
        $customer = new CustomerDetails(
            email: Customer::normalizeEmail($customer->email),
            firstName: $customer->firstName,
            lastName: $customer->lastName,
            country: $customer->country,
            customerType: $customer->customerType,
            companyName: $customer->companyName,
            taxId: $customer->taxId,
            billingAddress: $customer->billingAddress,
            businessDeclared: $customer->businessDeclared,
        );

        // The database takes accented and plain letters for equal, so it can find someone else's account for a lookalike address.
        // Paying would then put the subscription on that account. Refused before anything is reserved or created at Stripe.
        if (! $account && $this->belongsToLookalike($customer->email)) {
            throw new ExistingCustomerLoginRequired;
        }

        // A staff login must never become a customer login: that would lock the Owner or an operator out of their console.
        // Same answer as for an existing customer, so it reveals nothing about the address.
        if (! $account && User::query()->where('email', $customer->email)->whereNotNull('role')->exists()) {
            throw new ExistingCustomerLoginRequired;
        }

        if (! $account && is_string($existingStripeCustomer = Customer::findByEmail($customer->email)?->stripe_customer_id) && $existingStripeCustomer !== '') {
            // Checked before anything is reserved or created at Stripe.
            throw new ExistingCustomerLoginRequired;
        }

        $offer = $this->offers->resolve($selection, $customer->country, $customer->email, $currency, $promotionCode, $account);
        $price = $offer['price'];
        $promotion = $offer['promotion'];
        $customer = $this->foreignBuyer->handle($customer, $account);
        $market = $this->catalog->market($price->market);

        $sessionHash = CheckoutIntent::hashBrowserSession($browserSessionId);
        $locale = Locales::isSupported(app()->getLocale()) ? app()->getLocale() : Locales::default();
        $fingerprint = hash('sha256', json_encode($websiteTarget
            ? ['account_website', $account?->id, $websiteTarget->url, $websiteTarget->type->value]
            : [
                $sessionHash, $account?->id, $customer->email, strtoupper($customer->country),
                $price->money->currency->code, $price->stripePriceId, $selection->productType->value,
                $selection->tier->value, $selection->interval->value, $promotion?->id, $legalDocument?->id, ...($dpaDocument ? [$dpaDocument->id] : []),
            ], JSON_THROW_ON_ERROR));

        $inFlight = CheckoutIntent::query()->where('request_fingerprint', $fingerprint)->first();
        if ($inFlight) {
            if ($this->sameCheckoutRequest($inFlight, $customer, $price->stripePriceId, $selection, $promotion, $legalDocument, $dpaDocument, $websiteTarget, $sessionHash)) {
                return $inFlight;
            }
            // A completed purchase stands in the way only until its own subscription has ended: before that (also while the paid
            // subscription has not arrived yet) a second purchase for the same website would be a double payment.
            $finished = $inFlight->status === CheckoutStatus::Completed
                && Subscription::query()->where('checkout_intent_id', $inFlight->id)->get()->contains(fn (Subscription $subscription) => $subscription->status->hasEnded());
            if (! $finished && in_array($inFlight->status, [CheckoutStatus::Pending, CheckoutStatus::CheckoutCreated, CheckoutStatus::Cancelled, CheckoutStatus::Completed], true)) {
                throw new CheckoutInProgress;
            }
            $inFlight->update(['request_fingerprint' => null]);
        }

        // A double click or a resubmitted form reuses the open Stripe session
        // instead of creating a second one.
        $existing = CheckoutIntent::query()
            ->where('browser_session_hash', $sessionHash)
            ->where('customer_id', $account?->id)
            ->where('email', $customer->email)
            ->where('country', $customer->country)
            ->where('currency', $price->money->currency->code)
            ->where('product_type', $selection->productType->value)
            ->where('plan', $selection->tier->value)
            ->where('interval', $selection->interval->value)
            ->where('promotion_id', $promotion?->id)
            ->where('legal_document_version_id', $legalDocument?->id)
            ->where('dpa_document_version_id', $dpaDocument?->id)
            ->where('intended_website_url', $websiteTarget?->url)
            ->where('intended_website_type', $websiteTarget?->type->value)
            ->where('created_at', '>=', now()->subMinutes(self::REUSE_WINDOW_MINUTES))
            ->latest('id')
            ->first();

        if ($existing?->isReusable() && $this->sameBillingIdentity($existing, $customer)) {
            return $existing;
        }

        try {
            $intent = DB::transaction(function () use ($account, $customer, $price, $market, $promotion, $sessionHash, $legalDocument, $dpaDocument, $legalAccepted, $websiteTarget, $fingerprint, $locale, $earlyStart) {
                $intent = CheckoutIntent::create([
                    'status' => CheckoutStatus::Pending,
                    'customer_id' => $account?->id,
                    'email' => $customer->email,
                    'first_name' => $customer->firstName,
                    'last_name' => $customer->lastName,
                    'country' => $customer->country,
                    'customer_type' => $customer->customerType,
                    'company_name' => $customer->companyName,
                    'tax_id' => null,
                    'tax_identifier_encrypted' => $customer->taxId,
                    'billing_address' => $customer->billingAddress,
                    'business_purpose_declared_at' => $customer->businessDeclared ? now('UTC') : null,
                    'vat_validation_id' => $customer->vatValidationId,
                    'product_type' => $price->productType,
                    'plan' => $price->tier,
                    'interval' => $price->interval,
                    'market' => $price->marketGroup,
                    'currency' => $price->money->currency->code,
                    'locale' => $locale,
                    'amount' => $price->money->amount,
                    'tax_treatment' => $market->taxTreatment->value,
                    'stripe_price_id' => $price->stripePriceId,
                    'intended_website_url' => $websiteTarget?->url,
                    'intended_website_type' => $websiteTarget?->type,
                    'pricing_version' => $price->version,
                    'promotion_id' => $promotion?->id,
                    'promotion_code' => $promotion?->code,
                    'legal_document_version_id' => $legalAccepted ? $legalDocument?->id : null,
                    'legal_document_sha256' => $legalAccepted ? $legalDocument?->content_sha256 : null,
                    'dpa_document_version_id' => $legalAccepted ? $dpaDocument?->id : null,
                    'dpa_document_sha256' => $legalAccepted ? $dpaDocument?->content_sha256 : null,
                    'legal_accepted_at' => $legalAccepted ? now('UTC') : null,
                    'early_start_requested_at' => $earlyStart ? now('UTC') : null,
                    'browser_session_hash' => $sessionHash,
                    'request_fingerprint' => $fingerprint,
                ]);

                if ($promotion) {
                    $this->reservations->reserve($promotion, $intent, $price, $customer->email, $account?->id);
                }

                return $intent;
            }, attempts: 3);
        } catch (UniqueConstraintViolationException $exception) {
            $winner = CheckoutIntent::query()->where('request_fingerprint', $fingerprint)->first();
            if ($winner && $this->sameCheckoutRequest($winner, $customer, $price->stripePriceId, $selection, $promotion, $legalDocument, $dpaDocument, $websiteTarget, $sessionHash)) {
                return $winner;
            }
            if ($winner) {
                throw new CheckoutInProgress;
            }
            throw $exception;
        }

        try {
            $session = $this->gateway->createSession($intent, $promotion);
        } catch (CheckoutUnavailable $e) {
            if ($e->outcomeUnknown) {
                // A timeout/5xx may have happened after Stripe created the
                // Session. Keep the intent pending and the slot reserved;
                // a signed event can still resolve it by client_reference_id.
                $intent->update(['failure_reason' => $e->getMessage()]);
            } else {
                $intent->update(['status' => CheckoutStatus::Failed, 'failure_reason' => $e->getMessage()]);
                $intent->update(['request_fingerprint' => null]);
                $this->reservations->release($intent);
            }

            throw $e;
        }

        $intent = DB::transaction(function () use ($intent, $session) {
            $locked = CheckoutIntent::query()->whereKey($intent->id)->lockForUpdate()->firstOrFail();
            $locked->stripe_checkout_session_id ??= $session->id;
            $locked->stripe_checkout_url ??= $session->url;
            $locked->stripe_checkout_expires_at ??= $session->expiresAt;
            if ($locked->status === CheckoutStatus::Pending) {
                $locked->status = CheckoutStatus::CheckoutCreated;
            }
            $locked->save();

            return $locked;
        });
        $this->reservations->setExpiry($intent, $session->expiresAt);

        return $intent;
    }

    private function sameBillingIdentity(CheckoutIntent $intent, CustomerDetails $customer): bool
    {
        return Customer::normalizeEmail($intent->email) === Customer::normalizeEmail($customer->email)
            && $intent->first_name === $customer->firstName
            && $intent->last_name === $customer->lastName
            && strtoupper($intent->country) === strtoupper($customer->country)
            && $intent->customer_type === $customer->customerType
            && $intent->company_name === $customer->companyName
            && $intent->taxIdentifier() === $customer->taxId
            && ($intent->business_purpose_declared_at !== null) === $customer->businessDeclared
            && ($intent->vat_validation_id !== null) === ($customer->vatValidationId !== null)
            && $this->canonicalBillingAddress($intent->billing_address) === $this->canonicalBillingAddress($customer->billingAddress);
    }

    private function sameCheckoutRequest(
        CheckoutIntent $intent,
        CustomerDetails $customer,
        string $stripePriceId,
        PriceSelection $selection,
        ?Promotion $promotion,
        ?LegalDocumentVersion $legalDocument,
        ?LegalDocumentVersion $dpaDocument,
        ?WebsitePurchaseTarget $websiteTarget,
        string $sessionHash,
    ): bool {
        return $intent->isReusable()
            && $intent->browser_session_hash === $sessionHash
            && $this->sameBillingIdentity($intent, $customer)
            && $intent->stripe_price_id === $stripePriceId
            && $intent->product_type === $selection->productType
            && $intent->plan === $selection->tier
            && $intent->interval === $selection->interval
            && $intent->promotion_id === $promotion?->id
            && $intent->legal_document_version_id === $legalDocument?->id
            && $intent->dpa_document_version_id === $dpaDocument?->id
            && $intent->intended_website_url === $websiteTarget?->url
            && $intent->intended_website_type === $websiteTarget?->type;
    }

    /** @param array<string, mixed>|null $address @return array<string, mixed> */
    private function canonicalBillingAddress(?array $address): array
    {
        $address ??= [];
        ksort($address, SORT_STRING);

        return $address;
    }

    private function belongsToLookalike(string $email): bool
    {
        return collect([Customer::findByEmail($email)?->email, User::query()->where('email', $email)->first()?->email])->filter()
            ->contains(fn (string $stored) => Customer::normalizeEmail($stored) !== $email);
    }
}
