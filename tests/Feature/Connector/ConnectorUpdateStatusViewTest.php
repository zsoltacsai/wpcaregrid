<?php

namespace Tests\Feature\Connector;

use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Str;
use Tests\Concerns\OperatesConsole;
use Tests\TestCase;

/** The Connector update report as customers (EN/HU) and operators (EN) see it. */
final class ConnectorUpdateStatusViewTest extends TestCase
{
    use OperatesConsole, RefreshDatabase;

    private const RESULTS = ['STARTED', 'INSTALLED', 'FAILED', 'INTEGRITY_FAILED', 'FILESYSTEM_NOT_DIRECT', 'BUSY', 'OPTED_OUT', 'UNAVAILABLE'];

    private const LITERALS = [
        'en' => [
            'off' => 'Update available; automatic updates are off. You can enable them in WordPress → Settings → WP CareGrid.',
            'report' => 'Last Connector update report: Package verification failed; installation was refused.',
        ],
        'hu' => [
            'off' => 'Frissítés érhető el; az automatikus frissítések ki vannak kapcsolva. A WordPress → Beállítások → WP CareGrid oldalon engedélyezhetők.',
            'report' => 'A Connector-frissítés legutóbbi jelentése: A csomag ellenőrzése sikertelen; a telepítést elutasítottuk.',
        ],
    ];

    protected function setUp(): void
    {
        parent::setUp();
        $this->setUpBackups();
    }

    protected function tearDown(): void
    {
        $this->tearDownBackups();
        parent::tearDown();
    }

    private function site(string $version, ?array $status): array
    {
        $site = $this->consoleSite();
        $site['website']->activeConnector->update(['connector_version' => $version, 'update_status' => $status]);

        return $site;
    }

    public function test_every_reported_result_has_a_customer_text_in_both_languages(): void
    {
        foreach (['en', 'hu'] as $locale) {
            foreach (self::RESULTS as $result) {
                $key = "connector.update_results.{$result}";
                $this->assertNotSame($key, __($key, [], $locale), "{$locale} {$result}");
                $this->assertStringNotContainsString($result, __($key, [], $locale));
            }
        }
        $this->assertNotSame(__('connector.update_results.BUSY', [], 'en'), __('connector.update_results.BUSY', [], 'hu'));
    }

    public function test_customer_sees_the_opt_out_and_the_last_report_in_english_and_hungarian(): void
    {
        $site = $this->site('0.0.1', ['enabled' => false, 'result' => 'INTEGRITY_FAILED', 'attempt_id' => (string) Str::uuid(), 'target_version' => config('connector.latest_version')]);
        $website = $site['website'];
        foreach (self::LITERALS as $locale => $text) {
            $website->customer->user->forceFill(['locale' => $locale])->save();
            $html = $this->actingAs($website->customer->user)->get(route('account.websites.show', $website))->assertOk()->getContent();
            $this->assertStringContainsString(e($text['off']), $html, $locale);
            $this->assertStringContainsString(e($text['report']), $html, $locale);
            $this->assertStringNotContainsString('INTEGRITY_FAILED', $html, 'No raw result code for customers.');
            // Shown below the page heading, not above it.
            $this->assertGreaterThan(strpos($html, '<h1'), strpos($html, e($text['report'])));
        }
    }

    public function test_up_to_date_or_opted_in_sites_do_not_claim_updates_are_off(): void
    {
        $site = $this->site(config('connector.latest_version'), ['enabled' => false, 'result' => null, 'attempt_id' => null, 'target_version' => null]);
        $website = $site['website'];
        $this->actingAs($website->customer->user)->get(route('account.websites.show', $website))->assertOk()
            ->assertDontSee(__('connector.automatic_updates_off'))
            ->assertDontSee('Last Connector update report');
        $website->activeConnector->update(['connector_version' => '0.0.1', 'update_status' => ['enabled' => true, 'result' => 'BUSY', 'attempt_id' => null, 'target_version' => null]]);
        $this->get(route('account.websites.show', $website))->assertOk()
            ->assertDontSee(__('connector.automatic_updates_off'))
            ->assertSee('Last Connector update report: Update deferred while site work or a maintenance lock is present.');
    }

    public function test_operator_sees_the_report_below_the_page_heading(): void
    {
        $site = $this->site('0.0.1', ['enabled' => false, 'result' => 'FAILED', 'attempt_id' => (string) Str::uuid(), 'target_version' => config('connector.latest_version')]);
        $this->asOperator();
        $html = $this->get(route('operator.websites.show', $site['website']))->assertOk()->getContent();
        $report = 'Last Connector update report: Update did not complete. Please check the WordPress site.';
        $this->assertStringContainsString(e(self::LITERALS['en']['off']), $html);
        $this->assertStringContainsString($report, $html);
        $this->assertGreaterThan(strpos($html, '<h1'), strpos($html, $report));
    }
}
