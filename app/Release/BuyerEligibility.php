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

    /** Foreign buyers under the rule are companies that say what they buy for and identify themselves. */
    public function companiesOnly(string $country): bool
    {
        return $this->applies() && $this->code($country) !== 'HU';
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
