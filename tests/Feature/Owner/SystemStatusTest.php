<?php

namespace Tests\Feature\Owner;

use App\Connector\HealthStatus;
use App\Owner\SystemStatus;
use App\Security\Vulnerabilities\VulnerabilitySource;
use App\Security\Vulnerabilities\WordfenceFeed;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\Http;
use Tests\Concerns\ActsAsOwner;
use Tests\TestCase;

/** The system page reports states and never secret values. */
class SystemStatusTest extends TestCase
{
    use ActsAsOwner, RefreshDatabase;

    protected function setUp(): void
    {
        parent::setUp();
        config(['services.cloudflare.api_token' => null]);
        // The operator console row must not depend on a developer's .env (docs/PRODUCTION_OPERATOR_CONSOLE.md).
        config(['marketing_release.production_operator_console_requested' => false, 'marketing_release.production_operator_console_enabled' => false,
            'marketing_release.production_operator_surfaces' => null, 'marketing_release.production_operator_emails' => null,
            'marketing_release.production_operator_website_ids' => null, 'marketing_release.production_operator_session_epoch' => '0']);
    }

    /** @return array<string, HealthStatus> */
    private function states(): array
    {
        return collect(app(SystemStatus::class)->checks())->mapWithKeys(fn ($check) => [$check->key => $check->status])->all();
    }

    public function test_safety_switches_are_displayed_with_the_strict_reading(): void
    {
        // A non-canonical runtime value is shown as off, the same way the configuration files read the environment.
        config(['security.remediation.enabled' => 'off', 'admin_access.operator_full_admin' => 'no', 'backup.restore.enabled' => 'disabled', 'security.remediation.allow_disable_plugin' => 'garbage']);
        $this->assertSame(HealthStatus::Healthy, $this->states()['safety']);

        config(['backup.restore.enabled' => true]);
        $this->assertSame(HealthStatus::Attention, $this->states()['safety']);
    }

    public function test_the_backup_scheduler_is_shown_as_detail_rows_and_never_changes_the_safety_check(): void
    {
        $row = fn (string $key) => collect(app(SystemStatus::class)->checks())->firstWhere('key', $key);
        config(['backup.scheduler.enabled' => false, 'backup.scheduler.website_ids' => null]);
        $this->assertSame('Off', $row('safety')->details['Scheduled backups switch']);
        $this->assertSame('No list', $row('safety')->details['Scheduled backups: listed websites']);

        // On, but the gate is closed (production_owner without pilot/list): "safety" stays OK, which the staging deploy requires.
        $id = '0f5d3a52-7a3a-4a34-9d1f-3a7a6b1c0001';
        $this->app['env'] = 'production';
        config(['backup.scheduler.enabled' => true, 'backup.scheduler.website_ids' => $id, 'marketing_release.profile' => 'marketing_only']);
        $this->assertSame(HealthStatus::Healthy, $this->states()['safety']);
        $this->assertSame('OK', $row('safety')->level());
        $details = $row('safety')->details;
        $this->assertSame('On', $details['Scheduled backups switch']);
        $this->assertSame('Closed (release_profile_closed)', $details['Scheduled backups gate']);
        $this->assertSame('1', $details['Scheduled backups: listed websites']);
        $this->assertStringNotContainsString($id, json_encode($details).$row('safety')->summary);

        // Gate open (local/testing profile fallback): reported as open; the safety check is still untouched.
        $this->app['env'] = 'testing';
        $this->assertSame('Open', $row('safety')->details['Scheduled backups gate']);
        $this->assertSame(HealthStatus::Healthy, $this->states()['safety']);
        $this->assertStringNotContainsString('Scheduled', $row('safety')->summary);
    }

    public function test_every_part_is_reported_with_a_state(): void
    {
        $this->asOwner();

        $response = $this->get(route('owner.system'))->assertOk();
        foreach (['Application', 'Database', 'Queue', 'Scheduler', 'Connector API', 'Stripe', 'Cloudflare DNS', 'Backup storage', 'Security scanner', 'Mail', 'Privacy restore safety', 'Operator console (production)'] as $name) {
            $response->assertSee($name);
        }
        $this->assertCount(23, $this->states());
        $this->assertSame(HealthStatus::Healthy, $this->states()['public_purchase'], 'closed by default');
        $this->assertSame(HealthStatus::Healthy, $this->states()['owner_mutations'], 'owner changes closed by default');
        $this->assertSame(HealthStatus::Healthy, $this->states()['operator_console'], 'closed by default');
        $this->assertSame(HealthStatus::Healthy, $this->states()['privacy_retention']);
        $this->assertSame(HealthStatus::Healthy, $this->states()['privacy_exports']);
    }

    public function test_unreadable_vulnerability_manifest_does_not_make_owner_system_return_500(): void
    {
        if (PHP_OS_FAMILY !== 'Linux' || ! function_exists('posix_geteuid') || posix_geteuid() === 0) {
            $this->markTestSkipped('Unreadable-file permission checks require a non-root Linux test process.');
        }

        $directory = storage_path('framework/testing/system-unreadable-'.bin2hex(random_bytes(6)));
        mkdir($directory, 0700, true);
        $feedPath = $directory.'/vulnerabilities.json';
        $indexPath = WordfenceFeed::indexPathFor($feedPath);
        $manifest = [
            'format' => 'wordfence-intelligence-v3-scanner',
            'source' => 'wordfence',
            'endpoint' => 'https://www.wordfence.com/api/intelligence/v3/vulnerabilities/scanner',
            'generation' => str_repeat('a', 32),
            'started_at' => 1,
            'created_at' => 1,
            'entries' => 1,
            'records' => 1,
            'groups' => 1,
        ];
        file_put_contents($indexPath, json_encode($manifest, JSON_THROW_ON_ERROR));
        chmod($indexPath, 0000);
        clearstatcache(true, $indexPath);
        config(['security.vulnerabilities.source' => 'wordfence', 'security.vulnerabilities.feed_path' => $feedPath]);
        app()->instance(VulnerabilitySource::class, WordfenceFeed::fromConfig());
        $this->asOwner();

        try {
            $this->get(route('owner.system'))->assertOk()->assertSee(__('owner.system.checks.security_scanner'));
            $this->assertSame(HealthStatus::Unknown, $this->states()['security_scanner']);
        } finally {
            @chmod($indexPath, 0600);
            @unlink($indexPath);
            @rmdir($directory);
        }
    }

    public function test_disabled_privacy_retention_gate_is_visible_as_safe_and_enabled_value_requires_attention(): void
    {
        config()->set('privacy.destructive_retention_enabled', null);
        $this->asOwner();
        $this->get(route('owner.system'))->assertOk()
            ->assertSee('Privacy retention safety')
            ->assertSee('SAFE / DISABLED BY POLICY');
        $this->assertSame(HealthStatus::Healthy, $this->states()['privacy_retention']);

        config(['privacy.destructive_retention_enabled' => true]);
        $this->get(route('owner.system'))->assertOk()->assertSee('The destructive retention gate is enabled.');
        $this->assertSame(HealthStatus::Attention, $this->states()['privacy_retention']);

        config(['privacy.destructive_retention_enabled' => 'true']);
        $this->assertSame(HealthStatus::Healthy, $this->states()['privacy_retention']);
    }

    public function test_secret_values_are_never_shown(): void
    {
        $secrets = [
            'services.stripe.secret' => 'sk_test_SECRET_STRIPE_KEY_123',
            'services.stripe.key' => 'pk_test_PUBLISHABLE_456',
            'services.stripe.webhook_secret' => 'whsec_WEBHOOK_SECRET_789',
            'services.cloudflare.api_token' => 'cloudflare_secret_token_123',
            'backup.providers.s3.key' => 'AKIA_STORAGE_KEY',
            'backup.providers.s3.secret' => 'STORAGE_SECRET_VALUE',
            'backup.providers.s3.bucket' => 'private-bucket-name',
            'mail.mailers.smtp.password' => 'SMTP_PASSWORD_VALUE',
            'security.vulnerabilities.feed_key' => 'FEED_KEY_VALUE',
            'app.key' => 'base64:'.base64_encode(str_repeat('k', 32)),
        ];
        Http::fake(function ($request) {
            if (str_ends_with($request->url(), '/user/tokens/verify')) {
                return Http::response(['success' => true, 'result' => ['status' => 'active']]);
            }
            if (str_contains($request->url(), '/zones') && ! str_contains($request->url(), '/dns_records')) {
                return Http::response(['success' => true, 'result' => [['id' => '0123456789abcdef0123456789abcdef', 'name' => 'wpcaregrid.com']], 'result_info' => ['total_pages' => 1]]);
            }

            return Http::response(['success' => true, 'result' => [], 'result_info' => ['total_pages' => 1]]);
        });
        config($secrets + ['backup.storage' => 's3', 'mail.default' => 'smtp']);
        $this->asOwner();

        $response = $this->get(route('owner.system'))->assertOk()->assertSee('Configured')->assertSee('Test');
        foreach ($secrets as $value) {
            $response->assertDontSee($value, false);
        }
        $response->assertDontSee('sk_test_', false)->assertDontSee('whsec_', false);
    }

    public function test_missing_configuration_is_not_reported_as_healthy(): void
    {
        config([
            'services.stripe.secret' => null,
            'services.stripe.webhook_secret' => null,
            'backup.storage' => null,
            'mail.default' => 'log',
        ]);

        $states = $this->states();

        $this->assertSame(HealthStatus::Critical, $states['stripe']);
        $this->assertSame(HealthStatus::Critical, $states['backup_storage']);
        $this->assertSame(HealthStatus::Attention, $states['mail']);
        $this->assertSame(HealthStatus::Unknown, $states['scheduler'], 'Never seen running: unknown, not healthy.');
        $this->assertSame(HealthStatus::Unknown, $states['connector_api']);
        $this->assertSame(HealthStatus::Unknown, $states['security_scanner']);
        $this->assertSame(HealthStatus::Healthy, $states['database']);
        $this->assertSame(HealthStatus::Unknown, $states['cloudflare']);
        $cloudflare = collect(app(SystemStatus::class)->checks())->firstWhere('key', 'cloudflare');
        $this->assertSame('NOT CONFIGURED', $cloudflare->level());
        $this->assertTrue($cloudflare->optional);
    }

    public function test_cloudflare_status_checks_are_read_only_and_report_failures_as_warning(): void
    {
        config(['cloudflare.enabled' => true, 'services.cloudflare.api_token' => 'cloudflare-test-token', 'cloudflare.allowed_zones' => ['wpcaregrid.com']]);
        $statusCode = 200;
        Http::fake(function ($request) use (&$statusCode) {
            if ($statusCode === 403) {
                return Http::response(['success' => false], 403);
            }
            if (str_ends_with($request->url(), '/user/tokens/verify')) {
                return Http::response(['success' => true, 'result' => ['status' => 'active']]);
            }
            if (str_contains($request->url(), '/zones') && ! str_contains($request->url(), '/dns_records')) {
                return Http::response(['success' => true, 'result' => [['id' => '0123456789abcdef0123456789abcdef', 'name' => 'wpcaregrid.com']], 'result_info' => ['total_pages' => 1]]);
            }

            return Http::response(['success' => true, 'result' => [], 'result_info' => ['total_pages' => 1]]);
        });

        $this->assertSame(HealthStatus::Healthy, $this->states()['cloudflare']);
        Http::assertNotSent(fn ($request) => $request->method() !== 'GET');

        $statusCode = 403;
        $this->assertSame(HealthStatus::Attention, $this->states()['cloudflare']);
    }

    public function test_the_scheduler_heartbeat_decides_the_scheduler_state(): void
    {
        Cache::forever(SystemStatus::SCHEDULER_HEARTBEAT, now()->subMinute()->toIso8601String());
        $this->assertSame(HealthStatus::Healthy, $this->states()['scheduler']);

        Cache::forever(SystemStatus::SCHEDULER_HEARTBEAT, now()->subMinutes(10)->toIso8601String());
        $this->assertSame(HealthStatus::Critical, $this->states()['scheduler']);
    }

    public function test_the_scheduler_records_its_heartbeat(): void
    {
        $this->artisan('schedule:run')->assertSuccessful();

        $this->assertNotNull(Cache::get(SystemStatus::SCHEDULER_HEARTBEAT));
    }

    public function test_debug_mode_in_production_is_critical(): void
    {
        config(['app.debug' => true]);
        $this->app->detectEnvironment(fn () => 'production');

        $this->assertSame(HealthStatus::Critical, $this->states()['application']);
    }
}
