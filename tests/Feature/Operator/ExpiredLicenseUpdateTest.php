<?php

namespace Tests\Feature\Operator;

use App\Models\WebsiteEvent;
use App\Models\WebsiteJob;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Tests\Concerns\OperatesConsole;
use Tests\TestCase;

/** A plugin update with nothing to install names an expired license only when the inventory proves it (#592 PR-7). */
class ExpiredLicenseUpdateTest extends TestCase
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

    /** The plugin is skipped with NO_UPDATE_AVAILABLE; its stored license is as given. */
    private function skippedWith(?array $license): array
    {
        $site = $this->consoleSite();
        $this->asOperator();
        $this->post(route('operator.websites.updates.store', $site['website']), self::PLUGIN)->assertSessionHas('status');
        $job = WebsiteJob::sole();
        $this->pollJobs($site);
        $plugins = collect($site['website']->inventory->plugins)->map(function (array $plugin) use ($license) {
            if ($plugin['file'] === 'akismet/akismet.php') {
                $plugin['license'] = $license ?? ['status' => 'not_available'];
            }

            return $plugin;
        })->all();
        $site['website']->inventory->forceFill(['plugins' => $plugins])->save();
        $this->reportJob($site, $job->refresh(), 'skipped', 'NO_UPDATE_AVAILABLE', [])->assertSuccessful();

        return [$site, $job->refresh()];
    }

    public function test_a_proven_expired_license_is_recorded_and_named_to_the_operator_from_the_event_time_facts(): void
    {
        [$site] = $this->skippedWith(['status' => 'expired', 'source' => 'wpmudev', 'expires_at' => '2026-01-01']);

        $event = WebsiteEvent::where('event', 'update.not_run')->sole();
        $this->assertSame('expired', $event->data['license']);
        $this->assertSame('wpmudev', $event->data['license_source']);
        $this->get(route('operator.websites.show', $site['website']))->assertOk()
            ->assertSee('reports its license as expired (source: wpmudev)', false);

        // A later inventory that no longer says expired does not rewrite what was recorded for that update.
        $plugins = collect($site['website']->inventory->refresh()->plugins)->map(fn (array $p) => $p['file'] === 'akismet/akismet.php' ? [...$p, 'license' => ['status' => 'valid']] : $p)->all();
        $site['website']->inventory->forceFill(['plugins' => $plugins])->save();
        $this->get(route('operator.websites.show', $site['website']))->assertOk()
            ->assertSee('reports its license as expired (source: wpmudev)', false);
    }

    public function test_unknown_and_not_available_licenses_never_claim_expiry(): void
    {
        foreach ([['status' => 'unknown'], ['status' => 'not_available'], null] as $license) {
            WebsiteEvent::query()->delete();
            WebsiteJob::query()->delete();
            [$site] = $this->skippedWith($license);

            $event = WebsiteEvent::where('event', 'update.not_run')->sole();
            $this->assertArrayNotHasKey('license', $event->data);
            $this->get(route('operator.websites.show', $site['website']))->assertOk()
                ->assertDontSee('reports its license as expired', false);
        }
    }

    public function test_the_source_is_sanitised(): void
    {
        $this->skippedWith(['status' => 'expired', 'source' => '<script>alert(1)</script>']);

        $event = WebsiteEvent::where('event', 'update.not_run')->sole();
        $this->assertSame('expired', $event->data['license']);
        $this->assertArrayNotHasKey('license_source', $event->data);
    }
}
