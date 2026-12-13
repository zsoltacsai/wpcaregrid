<?php

namespace Tests\Feature\Operator;

use App\Connector\FunctionalCheckKinds;
use App\Connector\JobQueue;
use App\Connector\JobStatus;
use App\Connector\JobType;
use App\Models\WebsiteEvent;
use App\Models\WebsiteJob;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Validation\ValidationException;
use Tests\Concerns\OperatesConsole;
use Tests\TestCase;

/** FUNCTIONAL_CHECK: queued after an installed update, recorded honestly (#592 PR-8, docs/REMOTE_UPDATES_PLAN.md 3.1). */
class FunctionalCheckTest extends TestCase
{
    use OperatesConsole, RefreshDatabase;

    private const PLUGIN = ['kind' => 'plugin', 'target' => 'akismet/akismet.php', 'offered_version' => '5.4'];

    protected function setUp(): void
    {
        parent::setUp();
        $this->setUpBackups(['manual' => true, 'restore' => true, 'pre_update_backup' => false]);
        config(['backup.restore.enabled' => true]);
    }

    protected function tearDown(): void
    {
        $this->tearDownBackups();
        parent::tearDown();
    }

    /** @return array{0: array, 1: WebsiteJob} an update job delivered to the connector, not yet reported */
    private function deliveredUpdate(bool $capability = true, bool $woocommerce = false): array
    {
        $site = $this->consoleSite();
        if ($capability) {
            $connector = $site['website']->activeConnector;
            $connector->update(['capabilities' => [...$connector->capabilities, 'functional_check']]);
            // The capability snapshot follows the connector: refresh it the way a real inventory report does.
            $this->withHeaders($this->connectorHeaders($site))->postJson(route('api.v1.connector.inventory'), $this->inventoryPayload())->assertSuccessful();
            $site['website']->jobs()->delete();
        }
        if ($woocommerce) {
            $site['website']->inventory->forceFill(['woocommerce' => ['installed' => true, 'active' => true, 'version' => '9.0.0']])->save();
        }
        $this->asOperator();
        $this->post(route('operator.websites.updates.store', $site['website']), self::PLUGIN)->assertSessionHas('status');
        $job = WebsiteJob::where('type', JobType::UpdatePlugin)->sole();
        $this->pollJobs($site);

        return [$site, $job->refresh()];
    }

    private function checkJob(): ?WebsiteJob
    {
        return WebsiteJob::where('type', JobType::FunctionalCheck)->first();
    }

    public function test_an_installed_update_queues_one_check_with_kinds_only(): void
    {
        [$site, $update] = $this->deliveredUpdate();

        $this->reportJob($site, $update, 'success', 'PLUGIN_UPDATED', [])->assertSuccessful();

        $check = $this->checkJob();
        $this->assertNotNull($check);
        $this->assertSame(JobStatus::Queued, $check->status);
        $this->assertSame('system:functional-check', $check->requested_by);
        $this->assertEquals(['checks' => FunctionalCheckKinds::BASE, 'update_job_uuid' => $update->uuid], $check->payload);
        $this->assertSame(1, WebsiteJob::where('type', JobType::FunctionalCheck)->count());
    }

    public function test_woocommerce_adds_the_four_shop_checks(): void
    {
        [$site, $update] = $this->deliveredUpdate(woocommerce: true);

        $this->reportJob($site, $update, 'success', 'PLUGIN_UPDATED', [])->assertSuccessful();

        $this->assertSame([...FunctionalCheckKinds::BASE, ...FunctionalCheckKinds::WOOCOMMERCE], $this->checkJob()->payload['checks']);
    }

    public function test_a_connector_without_the_capability_gets_no_check_and_no_claim(): void
    {
        [$site, $update] = $this->deliveredUpdate(capability: false);

        $this->reportJob($site, $update, 'success', 'PLUGIN_UPDATED', [])->assertSuccessful();

        $this->assertNull($this->checkJob());
        $this->assertSame(0, WebsiteEvent::where('event', 'update.functional_check')->count());
        $this->assertSame(1, WebsiteEvent::where('event', 'update.completed')->count());
    }

    public function test_a_skipped_or_failed_update_queues_no_check(): void
    {
        foreach ([['skipped', 'NO_UPDATE_AVAILABLE'], ['failed', 'PLUGIN_UPDATE_FAILED']] as [$status, $code]) {
            WebsiteJob::query()->delete();
            [$site, $update] = $this->deliveredUpdate();
            $this->reportJob($site, $update, $status, $code, [], $status === 'failed' ? ['code' => $code, 'message' => 'x'] : null)->assertSuccessful();

            $this->assertNull($this->checkJob(), $status);
        }
    }

    public function test_the_automatic_check_can_be_switched_off(): void
    {
        config(['connector.functional_check.auto' => false]);
        [$site, $update] = $this->deliveredUpdate();

        $this->reportJob($site, $update, 'success', 'PLUGIN_UPDATED', [])->assertSuccessful();

        $this->assertNull($this->checkJob());
    }

    private function runCheck(array $site, array $results, string $status = 'success'): WebsiteEvent
    {
        $check = $this->checkJob();
        $this->pollJobs($site);
        $this->reportJob($site, $check->refresh(), $status, $status === 'success' ? 'FUNCTIONAL_CHECKED' : 'FUNCTIONAL_CHECK_FAILED', $status === 'success' ? ['functional' => ['checks' => $results]] : [], $status === 'success' ? null : ['code' => 'FUNCTIONAL_CHECK_FAILED', 'message' => 'x'])->assertSuccessful();

        return WebsiteEvent::where('event', 'update.functional_check')->sole();
    }

    private function allPass(): array
    {
        return array_map(fn () => ['result' => 'pass', 'http_code' => 200, 'code' => null], array_flip(FunctionalCheckKinds::BASE));
    }

    public function test_only_all_pass_claims_the_http_level(): void
    {
        [$site, $update] = $this->deliveredUpdate();
        $this->reportJob($site, $update, 'success', 'PLUGIN_UPDATED', [])->assertSuccessful();

        $event = $this->runCheck($site, $this->allPass());

        $this->assertEquals(['job' => $update->uuid, 'check_job' => $this->checkJob()->uuid, 'check_result' => 'pass', 'level' => 'functional_http', 'checked' => 'front_page:pass,login_page:pass,rest_root:pass'], $event->data);
        $this->assertSame('system', $event->actor_type);
    }

    public function test_fail_attention_unknown_and_a_missing_result_never_claim_the_level(): void
    {
        foreach ([
            ['fail', ['front_page' => 'fail']],
            ['attention', ['login_page' => 'attention']],
            ['unknown', ['rest_root' => 'unknown']],
            ['unknown', ['rest_root' => 'bogus']],
        ] as [$expected, $override]) {
            WebsiteJob::query()->delete();
            WebsiteEvent::query()->delete();
            [$site, $update] = $this->deliveredUpdate();
            $this->reportJob($site, $update, 'success', 'PLUGIN_UPDATED', [])->assertSuccessful();
            $results = $this->allPass();
            foreach ($override as $kind => $result) {
                $results[$kind]['result'] = $result;
            }

            $event = $this->runCheck($site, $results);

            $this->assertSame($expected, $event->data['check_result'], json_encode($override));
            $this->assertSame('health_check', $event->data['level']);
        }
    }

    public function test_the_connector_cannot_report_the_overall_result_itself(): void
    {
        [$site, $update] = $this->deliveredUpdate();
        $this->reportJob($site, $update, 'success', 'PLUGIN_UPDATED', [])->assertSuccessful();
        $results = $this->allPass();
        $results['front_page']['result'] = 'fail';

        $event = $this->runCheck($site, $results + ['overall' => 'pass']);

        $this->assertSame('fail', $event->data['check_result']);
    }

    public function test_a_check_job_that_failed_is_unknown_not_a_pass(): void
    {
        [$site, $update] = $this->deliveredUpdate();
        $this->reportJob($site, $update, 'success', 'PLUGIN_UPDATED', [])->assertSuccessful();

        $event = $this->runCheck($site, [], 'failed');

        $this->assertSame('unknown', $event->data['check_result']);
        $this->assertSame('health_check', $event->data['level']);
    }

    public function test_the_payload_takes_no_url_and_only_known_kinds(): void
    {
        $site = $this->consoleSite();
        $site['website']->activeConnector->update(['capabilities' => ['functional_check']]);
        $queue = app(JobQueue::class);

        foreach ([
            ['checks' => ['front_page'], 'url' => 'https://evil.example/'],
            ['checks' => ['https://evil.example/']],
            ['checks' => ['front_page', 'front_page']],
            ['checks' => []],
            [],
        ] as $payload) {
            try {
                $queue->queue($site['website']->load('activeConnector'), JobType::FunctionalCheck, $payload);
                $this->fail('accepted '.json_encode($payload));
            } catch (ValidationException) {
                $this->addToAssertionCount(1);
            }
        }
        $this->assertSame(0, WebsiteJob::where('type', JobType::FunctionalCheck)->count());
    }

    public function test_the_customer_sees_what_ran_and_what_did_not(): void
    {
        [$site, $update] = $this->deliveredUpdate();
        $this->reportJob($site, $update, 'success', 'PLUGIN_UPDATED', [])->assertSuccessful();
        $this->runCheck($site, $this->allPass());

        $this->actingAs($site['website']->customer->user, 'web')->get(route('account.websites.backups.index', $site['website']))->assertOk()
            ->assertSee(__('backups.events.update.functional_check'))
            ->assertSee(__('backups.functional_http.summary.pass'))
            ->assertSee(__('backups.functional_http.kinds.front_page').': '.__('backups.functional_http.results.pass'), false);
    }
}
