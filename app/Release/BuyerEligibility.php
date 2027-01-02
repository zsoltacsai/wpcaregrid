<?php

namespace App\Release;

/** Which kind of buyer may order from which billing country (config/foreign_sales.php). The one source for the form and the server. */
final class BuyerEligibility
{
    public function __construct(private readonly PublicPurchase $purchase) {}

    /** Does the country and buyer type rule bind this installation? */
    public function applies(): bool
    {
        return config('marketing_release.profile') === 'production_owner' || config('foreign_sales.enforced') === true;
    }

    public function allowsCountry(string $country): bool
    {
        $country = $this->code($country);

        return $country === 'HU' || ($this->purchase->allowsCountry($country) && (! $this->applies() || $this->needsVatNumber($country) || $this->needsSwissUid($country)));
    }

    /** A company from this country says what it buys for and identifies itself. */
    public function bindsCompanies(string $country): bool
    {
        return $this->applies() && $this->code($country) !== 'HU';
    }

    /** No private buyers from this country. */
    public function companiesOnly(string $country): bool
    {
        return $this->bindsCompanies($country) && ! (config('foreign_sales.eu_private_buyers') === true && $this->needsVatNumber($country));
    }

    public function needsVatNumber(string $country): bool
    {
        return $this->applies() && in_array($this->code($country), (array) config('foreign_sales.eu_company_countries'), true);
    }

    public function needsSwissUid(string $country): bool
    {
        return $this->applies() && in_array($this->code($country), (array) config('foreign_sales.swiss_company_countries'), true);
    }

    private function code(string $country): string
    {
        return strtoupper(trim($country));
    }
}
