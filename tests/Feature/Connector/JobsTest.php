<?php

namespace Tests\Feature\Connector;

use App\Connector\ConnectorError;
use App\Connector\JobQueue;
use App\Connector\JobStatus;
use App\Connector\JobType;
use App\Connector\PayloadBounds;
use App\Models\WebsiteJob;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Http\Request;
use Illuminate\Validation\ValidationException;
use PHPUnit\Framework\Attributes\DataProvider;
use Tests\Concerns\PairsConnectors;
use Tests\TestCase;

class JobsTest extends TestCase
{
    use PairsConnectors, RefreshDatabase;

    private function queue($website, JobType $type, array $payload = []): WebsiteJob
    {
        return app(JobQueue::class)->queue($website->load('activeConnector'), $type, $payload);
    }

    public function test_only_whitelisted_job_types_exist(): void
    {
        $this->assertSame(
            ['GET_INVENTORY', 'SITE_HEALTH', 'LICENSE_CHECK', 'UPDATE_PLUGIN', 'UPDATE_THEME', 'UPDATE_CORE', 'BACKUP_FILES', 'BACKUP_DATABASE', 'BACKUP_FULL', 'RESTORE', 'CREATE_ADMIN_SESSION',
                'SECURITY_SCAN', 'SECURITY_QUARANTINE', 'SECURITY_RESTORE_QUARANTINE', 'SECURITY_REPAIR_FILE', 'SECURITY_DISABLE_PLUGIN', 'FUNCTIONAL_CHECK'],
            array_column(JobType::cases(), 'value'),
        );

        foreach (['RUN_PHP', 'RUN_COMMAND', 'EXECUTE_CODE', 'EVAL'] as $forbidden) {
            $this->assertNull(JobType::tryFrom($forbidden));
            $this->assertSame(1, $this->artisan('connector:queue-job', ['website' => 'x', 'type' => $forbidden])->run());
        }
    }

    public function test_operators_queue_jobs_from_the_command_line(): void
    {
        $site = $this->pairedWebsite();
        $site['website']->jobs()->delete();

        $this->artisan('connector:queue-job', ['website' => $site['website']->uuid, 'type' => 'GET_INVENTORY'])->assertSuccessful();
        // Updates go through RequestUpdate (RequestUpdateTargetVersionTest): never a raw payload.
        $this->artisan('connector:queue-job', ['website' => $site['website']->uuid, 'type' => 'UPDATE_PLUGIN', '--payload' => '{"plugin":"akismet/akismet.php"}'])->assertFailed();
        $this->artisan('connector:queue-job', ['website' => $site['website']->uuid, 'type' => 'UPDATE_PLUGIN', '--payload' => '{"plugin":"../../wp-config.php"}', '--offered-version' => '5.4'])->assertFailed();

        // The site has no fresh compatibility evidence: RequestUpdate queues only the read-only refresh, never the update.
        $this->assertSame(['GET_INVENTORY', 'SITE_HEALTH'], $site['website']->jobs()->orderBy('id')->get()->map(fn ($job) => $job->type->value)->all());
    }

    public function test_polling_delivers_queued_jobs_once_marked(): void
    {
        $site = $this->pairedWebsite();

        $jobs = $this->withHeaders($this->connectorHeaders($site))->getJson(route('api.v1.connector.jobs'))->assertOk()->json('jobs');

        $this->assertCount(3, $jobs);
        $this->assertSame(['uuid', 'type', 'payload', 'created_at', 'attempt'], array_keys($jobs[0]));
        $this->assertSame(1, $jobs[0]['attempt']);
        $this->assertSame(3, WebsiteJob::where('status', 'delivered')->count());
        $this->assertNotNull($site['website']->activeConnector()->firstOrFail()->last_successful_poll_at);
    }

    /** @return array<string, array{JobType, array<string, mixed>}> */
    public static function malformedPayloads(): array
    {
        return [
            'plugin path traversal' => [JobType::UpdatePlugin, ['plugin' => '../../wp-config.php', 'target_version' => '5.4']],
            'plugin absolute path' => [JobType::UpdatePlugin, ['plugin' => '/var/www/html/evil.php', 'target_version' => '5.4']],
            'plugin download URL' => [JobType::UpdatePlugin, ['plugin' => 'akismet/akismet.php', 'target_version' => '5.4', 'package' => 'https://evil.example/x.zip']],
            'plugin missing' => [JobType::UpdatePlugin, ['target_version' => '5.4']],
            'plugin without target version' => [JobType::UpdatePlugin, ['plugin' => 'akismet/akismet.php']],
            'theme without target version' => [JobType::UpdateTheme, ['stylesheet' => 'twentytwentyfive']],
            'core without target version' => [JobType::UpdateCore, ['policy' => 'minor']],
            'plugin empty target version' => [JobType::UpdatePlugin, ['plugin' => 'akismet/akismet.php', 'target_version' => '']],
            // "0" reads as "no pin" on the Connector; a trailing newline must not pass the "$" anchor.
            'plugin zero target version' => [JobType::UpdatePlugin, ['plugin' => 'akismet/akismet.php', 'target_version' => '0']],
            'theme target version with trailing newline' => [JobType::UpdateTheme, ['stylesheet' => 'twentytwentyfive', 'target_version' => "1.3\n"]],
            'core target version with trailing newline' => [JobType::UpdateCore, ['policy' => 'minor', 'target_version' => "7.1.3\n"]],
            'theme path' => [JobType::UpdateTheme, ['stylesheet' => '../twentytwentyfive', 'target_version' => '1.3']],
            'theme code' => [JobType::UpdateTheme, ['stylesheet' => 'x', 'target_version' => '1.3', 'code' => '<?php system("id");']],
            'core without policy' => [JobType::UpdateCore, ['target_version' => '7.1.3']],
            'core bad version' => [JobType::UpdateCore, ['policy' => 'minor', 'target_version' => '7.1; rm -rf /']],
            'inventory extra field' => [JobType::GetInventory, ['hook' => 'init']],
        ];
    }

    #[DataProvider('malformedPayloads')]
    public function test_malformed_payloads_are_rejected(JobType $type, array $payload): void
    {
        $site = $this->pairedWebsite();

        $this->expectException(ValidationException::class);
        $this->queue($site['website'], $type, $payload);
    }

    public function test_valid_update_payloads_are_accepted(): void
    {
        $site = $this->pairedWebsite();

        $plugin = $this->queue($site['website'], JobType::UpdatePlugin, ['plugin' => 'akismet/akismet.php', 'target_version' => '5.4']);
        $theme = $this->queue($site['website'], JobType::UpdateTheme, ['stylesheet' => 'twentytwentyfive', 'target_version' => '1.3']);
        $core = $this->queue($site['website'], JobType::UpdateCore, ['policy' => 'minor', 'target_version' => '7.1.3']);

        $this->assertEquals(['plugin' => 'akismet/akismet.php', 'target_version' => '5.4'], $plugin->payload);
        $this->assertEquals(['stylesheet' => 'twentytwentyfive', 'target_version' => '1.3'], $theme->payload);
        $this->assertEquals(['policy' => 'minor', 'target_version' => '7.1.3'], $core->payload);
    }

    public function test_major_core_updates_need_the_service_policy(): void
    {
        $site = $this->pairedWebsite();

        try {
            $this->queue($site['website'], JobType::UpdateCore, ['policy' => 'major', 'target_version' => '7.2']);
            $this->fail('Major update was queued.');
        } catch (ValidationException) {
        }

        config(['connector.allow_major_core_updates' => true]);
        $this->assertSame('major', $this->queue($site['website'], JobType::UpdateCore, ['policy' => 'major', 'target_version' => '7.2'])->payload['policy']);
    }

    public function test_jobs_need_a_connected_site_an_active_plan_and_the_capability(): void
    {
        $unpaired = $this->websiteWithPlan('https://unpaired.example');
        $this->expectExceptionObject(ConnectorError::jobNotAllowed('website is not connected'));
        $this->queue($unpaired, JobType::GetInventory);
    }

    public function test_jobs_are_not_delivered_once_the_plan_lapses(): void
    {
        $site = $this->pairedWebsite();
        $site['website']->subscription->update(['status' => 'past_due']);

        $jobs = $this->withHeaders($this->connectorHeaders($site))->getJson(route('api.v1.connector.jobs'))->json('jobs');

        $this->assertSame([], $jobs);
        $this->assertSame(3, WebsiteJob::where('status', 'cancelled')->count());
    }

    public function test_jobs_needing_an_unadvertised_capability_are_refused(): void
    {
        $site = $this->pairedWebsite();
        $site['website']->activeConnector->update(['capabilities' => ['inventory']]);

        $this->expectException(ConnectorError::class);
        $this->queue($site['website']->refresh(), JobType::UpdatePlugin, ['plugin' => 'akismet/akismet.php', 'target_version' => '5.4']);
    }

    public function test_result_is_recorded_once_and_repeats_are_acknowledged(): void
    {
        $site = $this->pairedWebsite();
        $job = $this->withHeaders($this->connectorHeaders($site))->getJson(route('api.v1.connector.jobs'))->json('jobs.0');

        $result = ['status' => 'success', 'result_code' => 'INVENTORY_COLLECTED', 'started_at' => now()->toIso8601String(), 'completed_at' => now()->toIso8601String(), 'data' => ['inventory' => $this->inventoryPayload()]];

        $this->withHeaders($this->connectorHeaders($site))->postJson(route('api.v1.connector.jobs.result', $job['uuid']), $result)
            ->assertStatus(202)->assertJson(['status' => 'success', 'duplicate' => false]);

        // A retry after a lost response, or a conflicting late report, changes nothing.
        $this->withHeaders($this->connectorHeaders($site))->postJson(route('api.v1.connector.jobs.result', $job['uuid']), ['status' => 'failed', 'result_code' => 'LATE'])
            ->assertOk()->assertJson(['status' => 'success', 'duplicate' => true]);

        $record = WebsiteJob::where('uuid', $job['uuid'])->sole();
        $this->assertSame(JobStatus::Success, $record->status);
        $this->assertSame('INVENTORY_COLLECTED', $record->result_code);
        $this->assertNotNull($site['website']->refresh()->inventory);
    }

    public function test_undelivered_or_unknown_jobs_cannot_be_reported(): void
    {
        $site = $this->pairedWebsite();
        $queued = $site['website']->jobs()->first();

        $this->withHeaders($this->connectorHeaders($site))->postJson(route('api.v1.connector.jobs.result', $queued->uuid), ['status' => 'success', 'result_code' => 'OK'])
            ->assertStatus(409)->assertJsonPath('error.code', 'JOB_NOT_DELIVERED');
        $this->withHeaders($this->connectorHeaders($site))->postJson(route('api.v1.connector.jobs.result', '00000000-0000-0000-0000-000000000000'), ['status' => 'success', 'result_code' => 'OK'])
            ->assertStatus(404);
        $this->withHeaders($this->connectorHeaders($site))->postJson(route('api.v1.connector.jobs.result', 'not-a-uuid'), ['status' => 'success', 'result_code' => 'OK'])
            ->assertStatus(404);
    }

    public function test_malformed_results_are_rejected(): void
    {
        $site = $this->pairedWebsite();
        $job = $this->withHeaders($this->connectorHeaders($site))->getJson(route('api.v1.connector.jobs'))->json('jobs.0');
        $url = route('api.v1.connector.jobs.result', $job['uuid']);

        $this->withHeaders($this->connectorHeaders($site))->postJson($url, ['status' => 'running', 'result_code' => 'OK'])->assertStatus(422);
        $this->withHeaders($this->connectorHeaders($site))->postJson($url, ['status' => 'success', 'result_code' => 'lower case'])->assertStatus(422);
        $this->withHeaders($this->connectorHeaders($site))->postJson($url, ['status' => 'failed', 'result_code' => 'X', 'error' => ['code' => 'X']])->assertStatus(422);
    }

    public function test_result_payload_depth_is_bounded_before_job_state_changes(): void
    {
        $site = $this->pairedWebsite();
        $job = $this->withHeaders($this->connectorHeaders($site))->getJson(route('api.v1.connector.jobs'))->json('jobs.0');
        $nested = 'leaf';
        for ($i = 0; $i < 40; $i++) {
            $nested = ['node' => $nested];
        }

        $this->withHeaders($this->connectorHeaders($site))
            ->postJson(route('api.v1.connector.jobs.result', $job['uuid']), [
                'status' => 'success', 'result_code' => 'OK', 'data' => ['nested' => $nested],
            ])
            ->assertStatus(422)->assertJsonPath('error.code', 'INVALID_REQUEST');

        $this->assertSame(JobStatus::Delivered, $site['website']->jobs()->where('uuid', $job['uuid'])->value('status'));
        $this->assertNull($site['website']->jobs()->where('uuid', $job['uuid'])->value('result_code'));
    }

    public function test_declared_oversized_content_length_is_rejected_before_body_read(): void
    {
        $request = Request::create('/api/v1/connector/result', 'POST', [], [], [], [
            'CONTENT_LENGTH' => '1025',
        ], '');

        try {
            PayloadBounds::assert($request, 1024, 4, 16, 512);
            $this->fail('The declared body ceiling must be checked before reading content.');
        } catch (ConnectorError $error) {
            $this->assertSame('PAYLOAD_TOO_LARGE', $error->errorCode);
            $this->assertSame(413, $error->status);
        }
    }

    public function test_health_and_license_results_update_the_website(): void
    {
        $site = $this->pairedWebsite();
        $headers = $this->connectorHeaders($site);
        $jobs = collect($this->withHeaders($headers)->getJson(route('api.v1.connector.jobs'))->json('jobs'))->keyBy('type');

        $this->withHeaders($headers)->postJson(route('api.v1.connector.jobs.result', $jobs['GET_INVENTORY']['uuid']), ['status' => 'success', 'result_code' => 'INVENTORY_COLLECTED', 'data' => ['inventory' => $this->inventoryPayload()]])->assertStatus(202);
        $this->withHeaders($headers)->postJson(route('api.v1.connector.jobs.result', $jobs['SITE_HEALTH']['uuid']), ['status' => 'success', 'result_code' => 'HEALTH_CHECKED', 'data' => ['health' => ['status' => 'attention', 'findings' => [['id' => 'debug_mode', 'status' => 'warning', 'label' => 'Debug mode']]]]])->assertStatus(202);
        $this->withHeaders($headers)->postJson(route('api.v1.connector.jobs.result', $jobs['LICENSE_CHECK']['uuid']), ['status' => 'success', 'result_code' => 'LICENSES_CHECKED', 'data' => ['licenses' => [['file' => 'wp-rocket/wp-rocket.php', 'status' => 'expired', 'expires_at' => '2026-09-01', 'source' => 'plugin']]]])->assertStatus(202);

        $website = $site['website']->refresh();
        $this->assertSame('attention', $website->health_status->value);
        $this->assertSame('attention', $website->status->value);
        $this->assertSame('expired', collect($website->inventory->plugins)->firstWhere('file', 'wp-rocket/wp-rocket.php')['license']['status']);
        $this->assertSame('not_available', collect($website->inventory->plugins)->firstWhere('file', 'akismet/akismet.php')['license']['status']);
        $this->assertSame(['connect' => 'done', 'connection' => 'done', 'initial_check' => 'done', 'ready' => 'done'], $website->onboardingStates());
    }

    public function test_jobs_not_reported_after_max_attempts_expire(): void
    {
        $site = $this->pairedWebsite();

        for ($i = 0; $i < config('connector.max_job_attempts'); $i++) {
            $this->withHeaders($this->connectorHeaders($site))->getJson(route('api.v1.connector.jobs'));
        }

        $this->assertSame([], $this->withHeaders($this->connectorHeaders($site))->getJson(route('api.v1.connector.jobs'))->json('jobs'));
        $this->assertSame(3, WebsiteJob::where('status', 'expired')->count());
    }
}
