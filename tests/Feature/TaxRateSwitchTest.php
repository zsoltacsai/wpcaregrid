<?php

namespace Tests\Feature;

use App\Invoicing\ApprovedTaxDecision;
use App\Invoicing\NormalizedInvoiceRequest;
use App\Invoicing\Providers\SzamlazzDryRunProvider;
use App\Invoicing\SzamlazzTaxCodeRegistry;
use App\Invoicing\TaxLineCalculator;
use Tests\TestCase;

/** Tax code switch (AAM now, a VAT rate after the move to a company): the line follows the code, never the other way round. */
final class TaxRateSwitchTest extends TestCase
{
    public function test_the_registry_holds_exactly_the_codes_the_szamlazz_agent_documents(): void
    {
        $documented = ['TAHK', 'TAM', 'AAM', 'EUT', 'EUKT', 'F.AFA', 'K.AFA', 'HO', 'EUE', 'EUFADE', 'EUFAD37', 'ATK', 'NAM', 'EAM', 'KBAUK', 'KBAET',
            '0', '1', '2', '2.1', '3', '4', '4.8', '5', '5.5', '6', '7', '7.7', '8', '8.1', '9', '9.5', '10', '11', '12', '13', '13.5', '14', '15',
            '16', '17', '18', '19', '20', '21', '22', '23', '24', '25', '25.5', '26', '27'];
        $registered = array_map('strval', array_keys(SzamlazzTaxCodeRegistry::all()));
        sort($documented);
        sort($registered);
        $this->assertSame($documented, $registered);
        $this->assertNull(SzamlazzTaxCodeRegistry::rate('AAM'));
        $this->assertSame('27', SzamlazzTaxCodeRegistry::rate('27'));
        $this->assertSame('25.5', SzamlazzTaxCodeRegistry::rate('25.5'));
        $this->assertNull(SzamlazzTaxCodeRegistry::rate('28'));
    }

    public function test_exempt_codes_carry_no_vat(): void
    {
        foreach (['AAM', 'TAM', 'TAHK', 'EUT'] as $code) {
            $this->assertSame(['net' => 899000, 'tax' => 0, 'gross' => 899000, 'tax_code' => $code], TaxLineCalculator::forGross(899000, $code, 'HUF'));
        }
    }

    public function test_a_rate_is_extracted_from_the_final_price_without_changing_the_gross(): void
    {
        // EUR 127.00 at 27 %: net 100.00, VAT 27.00
        $this->assertSame(['net' => 10000, 'tax' => 2700, 'gross' => 12700, 'tax_code' => '27'], TaxLineCalculator::forGross(12700, '27', 'EUR'));
        // EUR 49.00 at 27 %: tax 10.4173 -> 10.42, net 38.58
        $this->assertSame(['net' => 3858, 'tax' => 1042, 'gross' => 4900, 'tax_code' => '27'], TaxLineCalculator::forGross(4900, '27', 'EUR'));
        // HUF 8 990 at 27 % in whole forint: tax 1 911.49 -> 1 911, net 7 079 (minor units x100)
        $this->assertSame(['net' => 707900, 'tax' => 191100, 'gross' => 899000, 'tax_code' => '27'], TaxLineCalculator::forGross(899000, '27', 'HUF'));
        // 0 % and a one-decimal rate
        $this->assertSame(['net' => 1000, 'tax' => 0, 'gross' => 1000, 'tax_code' => '0'], TaxLineCalculator::forGross(1000, '0', 'EUR'));
        $line = TaxLineCalculator::forGross(10000, '4.8', 'EUR');
        $this->assertSame(10000, $line['net'] + $line['tax']);
        $this->assertSame(458, $line['tax']);
        foreach ([0, 1, 99, 100, 12345, 999999] as $gross) {
            foreach (['5', '18', '27'] as $code) {
                foreach (['HUF', 'EUR'] as $currency) {
                    $line = TaxLineCalculator::forGross($gross, $code, $currency);
                    $this->assertSame($gross, $line['net'] + $line['tax']);
                    $this->assertGreaterThanOrEqual(0, $line['tax']);
                    $this->assertTrue(TaxLineCalculator::matches($line, $currency));
                }
            }
        }
    }

    public function test_unsupported_input_is_refused(): void
    {
        $this->expectException(\InvalidArgumentException::class);
        TaxLineCalculator::forGross(1000, '28', 'EUR');
    }

    private function request(array $line, string $currency = 'EUR'): NormalizedInvoiceRequest
    {
        $today = now()->toDateString();

        return new NormalizedInvoiceRequest(
            'wpcg-invoice-1', $currency, $line['gross'], $today, $today, $today, $today, 'bank_transfer',
            ['name' => 'Seller', 'country' => 'HU', 'postal_code' => '1111', 'city' => 'Budapest', 'address' => 'Test street 1'],
            ['name' => 'Buyer', 'country' => 'HU', 'postal_code' => '1111', 'city' => 'Budapest', 'address' => 'Example street 1'],
            'Maintenance subscription',
            new ApprovedTaxDecision('approved-test-decision', 1, $line, 'hu', '395.5', 'MNB'),
        );
    }

    public function test_the_provider_validation_ties_the_tax_amount_to_the_code(): void
    {
        $provider = app(SzamlazzDryRunProvider::class);
        $ok27 = TaxLineCalculator::forGross(12700, '27', 'EUR');
        $this->assertSame([], $provider->validate($this->request($ok27))->errors);
        $this->assertStringContainsString('<afakulcs>27</afakulcs>', (string) $provider->validate($this->request($ok27))->xml);
        $this->assertTrue($provider->validate($this->request(TaxLineCalculator::forGross(12700, 'AAM', 'EUR')))->valid);

        // 27 % on a line that carries no VAT, AAM on a line that carries VAT, a wrong split: all refused
        foreach ([
            ['net' => 12700, 'tax' => 0, 'gross' => 12700, 'tax_code' => '27'],
            ['net' => 10000, 'tax' => 2700, 'gross' => 12700, 'tax_code' => 'AAM'],
            ['net' => 10100, 'tax' => 2600, 'gross' => 12700, 'tax_code' => '27'],
        ] as $line) {
            $this->assertContains('tax_amount_does_not_match_tax_code', $provider->validate($this->request($line))->errors, json_encode($line));
        }
    }
}
