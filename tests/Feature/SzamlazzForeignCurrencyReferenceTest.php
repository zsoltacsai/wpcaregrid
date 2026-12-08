<?php

namespace Tests\Feature;

use App\Invoicing\ApprovedTaxDecision;
use App\Invoicing\NormalizedInvoiceRequest;
use App\Invoicing\Providers\SzamlazzDryRunProvider;
use Tests\TestCase;

/** Foreign-currency invoices: fixed per-currency prices, the invoice only carries a reference rate (MNB filled by Számlázz.hu). */
final class SzamlazzForeignCurrencyReferenceTest extends TestCase
{
    private function request(string $currency, ?string $rate, ?string $bank): NormalizedInvoiceRequest
    {
        $today = now()->toDateString();

        return new NormalizedInvoiceRequest(
            'wpcg-invoice-1', $currency, 8990, $today, $today, $today, $today, 'bank_transfer',
            ['name' => 'Seller', 'country' => 'HU', 'postal_code' => '1111', 'city' => 'Budapest', 'address' => 'Test street 1'],
            ['name' => 'Buyer', 'country' => 'DE', 'postal_code' => '10115', 'city' => 'Berlin', 'address' => 'Example street 1'],
            'Maintenance subscription',
            new ApprovedTaxDecision('approved-test-decision', 1, ['net' => 8990, 'tax' => 0, 'gross' => 8990, 'tax_code' => 'AAM'], 'en', $rate, $bank),
        );
    }

    public function test_mnb_without_a_rate_is_valid_and_the_xml_leaves_the_rate_to_the_provider(): void
    {
        foreach (['EUR', 'USD', 'GBP'] as $currency) {
            $result = app(SzamlazzDryRunProvider::class)->validate($this->request($currency, null, 'MNB'));
            $this->assertTrue($result->valid, $currency.': '.implode(',', $result->errors));
            $this->assertStringContainsString('<arfolyamBank>MNB</arfolyamBank>', (string) $result->xml);
            $this->assertStringNotContainsString('<arfolyam>', (string) $result->xml);
            $this->assertStringContainsString('<penznem>'.$currency.'</penznem>', (string) $result->xml);
        }
    }

    public function test_an_explicit_rate_is_still_sent(): void
    {
        $result = app(SzamlazzDryRunProvider::class)->validate($this->request('EUR', '395.5', 'MNB'));
        $this->assertTrue($result->valid);
        $this->assertStringContainsString('<arfolyam>395.5</arfolyam>', (string) $result->xml);
    }

    public function test_any_other_bank_still_needs_an_explicit_rate_and_a_missing_bank_is_refused(): void
    {
        $provider = app(SzamlazzDryRunProvider::class);
        $this->assertContains('foreign_currency_exchange_reference_missing', $provider->validate($this->request('EUR', null, 'ECB'))->errors);
        $this->assertContains('foreign_currency_exchange_reference_missing', $provider->validate($this->request('EUR', '395.5', null))->errors);
        $this->assertContains('foreign_currency_exchange_reference_missing', $provider->validate($this->request('EUR', null, null))->errors);
        $this->assertContains('invalid_foreign_currency_exchange_reference', $provider->validate($this->request('EUR', 'abc', 'MNB'))->errors);
        foreach (['0', '0.0', '0,00'] as $zero) {
            $this->assertContains('invalid_foreign_currency_exchange_reference', $provider->validate($this->request('EUR', $zero, 'MNB'))->errors, $zero);
        }
    }

    public function test_huf_needs_no_reference(): void
    {
        $this->assertTrue(app(SzamlazzDryRunProvider::class)->validate($this->request('HUF', null, null))->valid);
    }
}
