<?php

namespace Tests\Feature\Connector;

use App\Backups\BackupReason;
use App\Connector\JobStatus;
use App\Connector\JobType;
use App\Connector\RequestUpdate;
use App\Connector\UpdateRefused;
use App\Models\Backup;
use App\Models\WebsiteEvent;
use App\Models\WebsiteJob;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Tests\Concerns\OperatesConsole;
use Tests\TestCase;

/**
 * #592 PR-1: every update is pinned to the version the server resolved from the
 * stored inventory, and only queued when the operator was shown that same version.
 * The shown version is compared, never used as the target (the #589 group-digest
 * pattern: the server recomputes what was shown and refuses on any difference).
 */
class RequestUpdateTargetVersionTest extends TestCase
{
    use OperatesConsole, RefreshDatabase;

    protected function setUp(): void
    {
        parent::setUp();
        $this->setUpBackups(['manual' => true, 'pre_update_backup' => false]);
    }

    protected function tearDown(): void
    {
        $this->tearDownBackups();
        parent::tearDown();
    }

    public function test_plugin_theme_and_core_updates_are_pinned_to_the_offered_version(): void
    {
        $site = $this->consoleSite();
        $this->reportInventory($site, function (array &$inventory) {
            $inventory['themes'][0] = ['update_available' => true, 'new_version' => '1.3'] + $inventory['themes'][0];
        });
        $operator = $this->asOperator();
        $url = route('operator.websites.updates.store', $site['website']);

        $this->post($url, ['kind' => 'plugin', 'target' => 'akismet/akismet.php', 'offered_version' => '5.4'])->assertSessionHas('status', __('operator.updates.queued'));
        $this->post($url, ['kind' => 'theme', 'target' => 'twentytwentyfive', 'offered_version' => '1.3'])->assertSessionHas('status', __('operator.updates.queued'));
        $this->post($url, ['kind' => 'core', 'offered_version' => '7.1.3'])->assertSessionHas('status', __('operator.updates.queued'));

        $jobs = WebsiteJob::orderBy('id')->get();
        $this->assertSame([JobType::UpdatePlugin, JobType::UpdateTheme, JobType::UpdateCore], $jobs->pluck('type')->all());
        $this->assertEquals(['plugin' => 'akismet/akismet.php', 'target_version' => '5.4'], $jobs[0]->payload);
        $this->assertEquals(['stylesheet' => 'twentytwentyfive', 'target_version' => '1.3'], $jobs[1]->payload);
        $this->assertEquals(['policy' => 'minor', 'target_version' => '7.1.3'], $jobs[2]->payload);
        $this->assertSame(['operator:'.$operator->id], $jobs->pluck('requested_by')->unique()->values()->all());

        // The Connector receives the pinned version and skips the update when WordPress offers anything else.
        $delivered = collect($this->pollJobs($site))->keyBy('type');
        $this->assertSame('5.4', $delivered['UPDATE_PLUGIN']['payload']['target_version']);
        $this->assertSame('1.3', $delivered['UPDATE_THEME']['payload']['target_version']);
        $this->assertSame('7.1.3', $delivered['UPDATE_CORE']['payload']['target_version']);
    }

    public function test_a_different_or_missing_shown_version_is_refused_and_nothing_starts(): void
    {
        $this->setUpBackups(['manual' => true, 'pre_update_backup' => true]);
        $site = $this->consoleSite();
        $this->asOperator();
        $url = route('operator.websites.updates.store', $site['website']);

        // Eight refusals and two invalid inputs: within the operator-update limit of ten a minute.
        foreach ([['plugin', 'akismet/akismet.php', '5.3'], ['plugin', 'akismet/akismet.php', '5.4.0'], ['plugin', 'akismet/akismet.php', 'v5.4'],
            ['plugin', 'akismet/akismet.php', str_repeat('5', 100)], ['plugin', 'akismet/akismet.php', null], ['plugin', 'akismet/akismet.php', ''],
            ['core', null, '7.1.2'], ['core', null, null]] as [$kind, $target, $shown]) {
            $data = array_filter(['kind' => $kind, 'target' => $target], fn ($v) => $v !== null) + ($shown === null ? [] : ['offered_version' => $shown]);
            $this->post($url, $data)->assertSessionHas('operator_error', fn ($e) => $e['code'] === 'UPDATE_OFFER_CHANGED' && $e['kind'] === 'input'
                && $e['message'] === __('operator.refusals.UPDATE_OFFER_CHANGED'));
        }
        $this->post($url, ['kind' => 'plugin', 'target' => 'akismet/akismet.php', 'offered_version' => str_repeat('5', 192)])->assertSessionHasErrors('offered_version');
        $this->post($url, ['kind' => 'plugin', 'target' => 'akismet/akismet.php', 'offered_version' => ['5.4']])->assertSessionHasErrors('offered_version');

        $this->assertSame(0, WebsiteJob::count(), 'No update, backup or check job is queued.');
        $this->assertSame(0, Backup::count());
        $this->assertSame(0, WebsiteEvent::where('event', 'like', 'update.%')->count());
    }

    public function test_an_offer_that_changed_after_the_page_was_loaded_is_refused_until_the_operator_sees_it(): void
    {
        $site = $this->consoleSite();
        $this->asOperator();
        $url = route('operator.websites.updates.store', $site['website']);
        $this->get(route('operator.websites.show', $site['website']))->assertOk()->assertSee('name="offered_version" value="5.4"', false);

        // WordPress now offers 5.5; the page the operator approved still said 5.4.
        $this->reportInventory($site, function (array &$inventory) {
            $inventory['plugins'][0]['new_version'] = '5.5';
        });
        $this->post($url, ['kind' => 'plugin', 'target' => 'akismet/akismet.php', 'offered_version' => '5.4'])
            ->assertSessionHas('operator_error', fn ($e) => $e['code'] === 'UPDATE_OFFER_CHANGED');
        $this->assertSame(0, WebsiteJob::count());

        $this->get(route('operator.websites.show', $site['website']))->assertOk()->assertSee('name="offered_version" value="5.5"', false);
        $this->post($url, ['kind' => 'plugin', 'target' => 'akismet/akismet.php', 'offered_version' => '5.5'])->assertSessionHas('status');
        $this->assertSame('5.5', WebsiteJob::sole()->payload['target_version']);
    }

    public function test_the_browser_cannot_choose_the_target_version(): void
    {
        $site = $this->consoleSite();
        $this->asOperator();

        $this->post(route('operator.websites.updates.store', $site['website']), [
            'kind' => 'plugin', 'target' => 'akismet/akismet.php', 'offered_version' => '5.4', 'target_version' => '9.9', 'backup_uuid' => '00000000-0000-4000-8000-000000000000',
        ])->assertSessionHas('status');

        $this->assertEquals(['plugin' => 'akismet/akismet.php', 'target_version' => '5.4'], WebsiteJob::sole()->payload);
    }

    public function test_an_update_without_a_pinnable_version_in_the_inventory_is_refused(): void
    {
        $site = $this->consoleSite();
        $this->asOperator();
        $url = route('operator.websites.updates.store', $site['website']);

        foreach ([null, 'latest', '5.4; rm -rf /', '5..4'] as $reported) {
            $this->reportInventory($site, function (array &$inventory) use ($reported) {
                $inventory['plugins'][0]['new_version'] = $reported;
                $inventory['core']['latest_version'] = $reported;
            });
            foreach ([['kind' => 'plugin', 'target' => 'akismet/akismet.php'], ['kind' => 'core']] as $data) {
                $this->post($url, $data + ['offered_version' => (string) $reported])
                    ->assertSessionHas('operator_error', fn ($e) => $e['code'] === 'TARGET_VERSION_UNKNOWN' && $e['kind'] === 'input');
            }
        }

        $this->assertSame(0, WebsiteJob::count());
        $this->assertSame(0, Backup::count());
    }

    /**
     * "0" or "" would read as "no pin" on the Connector (a falsy target), a trailing newline is
     * not a version, and an offer that is not newer than the installed version is never pinned.
     */
    public function test_a_zero_empty_malformed_or_not_newer_offer_is_never_pinned(): void
    {
        $site = $this->consoleSite();
        $website = $site['website'];
        $request = fn (string $kind, ?string $identifier, string $shown) => app(RequestUpdate::class)($website->refresh(), $kind, $identifier, $shown, 'operator:1');
        $offer = function (?string $plugin, ?string $core, ?string $installedPlugin = '5.3', ?string $installedCore = '7.1.2') use ($website) {
            $inventory = $website->inventory()->firstOrFail();
            $plugins = $inventory->plugins;
            $plugins[0] = array_merge($plugins[0], ['new_version' => $plugin, 'version' => $installedPlugin]);
            $inventory->update(['plugins' => $plugins, 'core' => array_merge($inventory->core, ['latest_version' => $core, 'version' => $installedCore])]);
        };

        foreach ([
            ['0', '0'], ['', ''], ["5.4\n", "7.1.3\n"],       // falsy on the Connector, or not a version
            ['5.3', '7.1.2'],                                   // same as installed
            ['5.2', '7.1.1'], ['4.9', '6.9'],                   // a downgrade
        ] as [$plugin, $core]) {
            $offer($plugin, $core);
            foreach ([['plugin', 'akismet/akismet.php', $plugin], ['core', null, $core]] as [$kind, $identifier, $shown]) {
                try {
                    $request($kind, $identifier, $shown);
                    $this->fail("{$kind} offer ".json_encode($shown).' was pinned');
                } catch (UpdateRefused $refused) {
                    $this->assertSame('TARGET_VERSION_UNKNOWN', $refused->errorCode, json_encode([$kind, $shown]));
                }
            }
        }

        // An installed version the inventory does not report cannot be shown to be older.
        $offer('5.4', '7.1.3', null, null);
        foreach ([['plugin', 'akismet/akismet.php', '5.4'], ['core', null, '7.1.3']] as [$kind, $identifier, $shown]) {
            try {
                $request($kind, $identifier, $shown);
                $this->fail("{$kind} offer without an installed version was pinned");
            } catch (UpdateRefused $refused) {
                $this->assertSame('TARGET_VERSION_UNKNOWN', $refused->errorCode);
            }
        }
        $this->assertSame(0, WebsiteJob::count());
        $this->assertSame(0, Backup::count());

        // The operator sees the same refusal for a downgrade offer; a newer offer still queues.
        $this->asOperator();
        $url = route('operator.websites.updates.store', $website);
        $offer('5.2', '7.1.3');
        $this->post($url, ['kind' => 'plugin', 'target' => 'akismet/akismet.php', 'offered_version' => '5.2'])
            ->assertSessionHas('operator_error', fn ($e) => $e['code'] === 'TARGET_VERSION_UNKNOWN' && $e['kind'] === 'input');
        $this->assertSame(0, WebsiteJob::count());
        $offer('5.10', '7.1.3');
        $this->post($url, ['kind' => 'plugin', 'target' => 'akismet/akismet.php', 'offered_version' => '5.10'])->assertSessionHas('status');
        $this->assertSame('5.10', WebsiteJob::sole()->payload['target_version']);
    }

    public function test_core_minor_and_major_policy_is_unchanged(): void
    {
        $site = $this->consoleSite();
        $this->reportInventory($site, function (array &$inventory) {
            $inventory['core']['latest_version'] = '7.2';
        });
        $this->asOperator();
        $url = route('operator.websites.updates.store', $site['website']);

        $this->post($url, ['kind' => 'core', 'offered_version' => '7.2'])
            ->assertSessionHas('operator_error', fn ($e) => $e['code'] === 'MAJOR_CORE_UPDATE_NOT_ALLOWED');
        $this->assertSame(0, WebsiteJob::count());

        config(['connector.allow_major_core_updates' => true]);
        $this->post($url, ['kind' => 'core', 'offered_version' => '7.2'])->assertSessionHas('status');
        $this->assertEquals(['policy' => 'major', 'target_version' => '7.2'], WebsiteJob::sole()->payload);
    }

    public function test_the_version_comes_only_from_the_requested_websites_own_inventory(): void
    {
        $mine = $this->consoleSite('https://mine.example');
        $other = $this->consoleSite('https://other.example');
        $this->assertNotSame($mine['website']->customer_id, $other['website']->customer_id);
        $this->reportInventory($other, function (array &$inventory) {
            $inventory['plugins'][0]['new_version'] = '6.0';
            $inventory['plugins'][] = ['file' => 'other/other.php', 'slug' => 'other', 'name' => 'Other', 'version' => '1.0', 'active' => true, 'update_available' => true, 'new_version' => '1.1'];
        });
        $this->asOperator();
        $url = route('operator.websites.updates.store', $mine['website']);

        // Another customer's offer is neither a target nor a version for this site.
        $this->post($url, ['kind' => 'plugin', 'target' => 'other/other.php', 'offered_version' => '1.1'])
            ->assertSessionHas('operator_error', fn ($e) => $e['code'] === 'NO_UPDATE_AVAILABLE');
        $this->post($url, ['kind' => 'plugin', 'target' => 'akismet/akismet.php', 'offered_version' => '6.0'])
            ->assertSessionHas('operator_error', fn ($e) => $e['code'] === 'UPDATE_OFFER_CHANGED');
        $this->assertSame(0, WebsiteJob::count());

        $this->post($url, ['kind' => 'plugin', 'target' => 'akismet/akismet.php', 'offered_version' => '5.4'])->assertSessionHas('status');
        $this->assertSame('5.4', $mine['website']->jobs()->sole()->payload['target_version']);
        $this->assertSame(0, $other['website']->jobs()->count());
    }

    public function test_the_pinned_version_reaches_the_pre_update_backup_and_a_secret_free_audit(): void
    {
        $this->setUpBackups(['manual' => true, 'pre_update_backup' => true]);
        $site = $this->consoleSite();
        $operator = $this->asOperator();

        $this->post(route('operator.websites.updates.store', $site['website']), ['kind' => 'plugin', 'target' => 'akismet/akismet.php', 'offered_version' => '5.4'])
            ->assertSessionHas('status', __('operator.updates.queued_after_backup'));

        $update = WebsiteJob::where('type', JobType::UpdatePlugin)->sole();
        $this->assertSame(JobStatus::Waiting, $update->status);
        $this->assertSame('5.4', $update->payload['target_version']);
        $this->assertSame(BackupReason::PreUpdate, $update->backup->reason);
        $this->assertEquals(['kind' => 'plugin', 'identifier' => 'akismet/akismet.php', 'previous_version' => '5.3', 'target_version' => '5.4'], $update->backup->update_target);

        $requested = WebsiteEvent::where('event', 'update.requested')->sole();
        $this->assertEquals(['job' => $update->uuid, 'type' => 'UPDATE_PLUGIN', 'target' => 'akismet/akismet.php', 'target_version' => '5.4'], $requested->data);
        $this->assertSame($operator->id, $requested->actor_user_id);
        $audit = json_encode(WebsiteEvent::all()->map->only(['event', 'data', 'actor_type', 'actor_user_id'])->all());
        $this->assertStringNotContainsString($site['credential'], $audit);
        $this->assertDoesNotMatchRegularExpression('/password|secret|token|credential/i', $audit);
    }

    public function test_the_command_line_takes_the_same_path_and_cannot_set_server_fields(): void
    {
        $site = $this->consoleSite();
        $uuid = $site['website']->uuid;
        $queue = fn (string $type, ?string $payload, ?string $offered) => $this->artisan('connector:queue-job', array_filter(
            ['website' => $uuid, 'type' => $type, '--payload' => $payload, '--offered-version' => $offered], fn ($v) => $v !== null));

        $queue('UPDATE_PLUGIN', '{"plugin":"akismet/akismet.php"}', null)->assertFailed();
        $queue('UPDATE_PLUGIN', '{"plugin":"akismet/akismet.php"}', '5.3')->expectsOutputToContain('UPDATE_OFFER_CHANGED')->assertFailed();
        $queue('UPDATE_PLUGIN', '{"plugin":"akismet/akismet.php","target_version":"5.3"}', '5.4')->assertFailed();
        $queue('UPDATE_PLUGIN', '{"plugin":"akismet/akismet.php","backup_uuid":"00000000-0000-4000-8000-000000000000"}', '5.4')->assertFailed();
        $queue('UPDATE_PLUGIN', '{"plugin":["akismet/akismet.php"]}', '5.4')->assertFailed();
        $queue('UPDATE_CORE', '{"policy":"major"}', '7.1.3')->assertFailed();
        $queue('UPDATE_THEME', '{"stylesheet":"twentytwentyfive"}', '1.2')->expectsOutputToContain('NO_UPDATE_AVAILABLE')->assertFailed();
        $this->assertSame(0, WebsiteJob::count());

        $queue('UPDATE_PLUGIN', '{"plugin":"akismet/akismet.php"}', '5.4')->assertSuccessful();
        $queue('UPDATE_CORE', null, '7.1.3')->assertSuccessful();

        $jobs = WebsiteJob::orderBy('id')->get();
        $this->assertEquals(['plugin' => 'akismet/akismet.php', 'target_version' => '5.4'], $jobs[0]->payload);
        $this->assertEquals(['policy' => 'minor', 'target_version' => '7.1.3'], $jobs[1]->payload);
        $this->assertSame(['operator'], $jobs->pluck('requested_by')->unique()->values()->all());
    }

    public function test_the_command_line_refuses_an_offered_version_on_a_job_that_is_not_an_update(): void
    {
        $site = $this->consoleSite();
        $uuid = $site['website']->uuid;

        $this->artisan('connector:queue-job', ['website' => $uuid, 'type' => 'GET_INVENTORY', '--offered-version' => '5.4'])
            ->expectsOutputToContain('--offered-version applies to update jobs only')->assertFailed();
        $this->artisan('connector:queue-job', ['website' => $uuid, 'type' => 'SITE_HEALTH', '--offered-version' => ''])->assertFailed();
        $this->assertSame(0, WebsiteJob::count());

        $this->artisan('connector:queue-job', ['website' => $uuid, 'type' => 'GET_INVENTORY'])->assertSuccessful();
        $this->assertSame(JobType::GetInventory, WebsiteJob::sole()->type);
    }

    public function test_the_console_shows_the_pinned_version_and_explains_a_skipped_mismatch(): void
    {
        $site = $this->consoleSite();
        $this->asOperator();
        $this->post(route('operator.websites.updates.store', $site['website']), ['kind' => 'plugin', 'target' => 'akismet/akismet.php', 'offered_version' => '5.4'])->assertSessionHas('status');
        $job = WebsiteJob::sole();
        $this->pollJobs($site);

        $this->reportJob($site, $job->refresh(), 'skipped', 'TARGET_VERSION_UNAVAILABLE', ['plugin' => 'akismet/akismet.php', 'previous_version' => '5.3', 'target_version' => '5.4', 'offered_version' => '5.5'])->assertSuccessful();

        $this->assertSame(JobStatus::Skipped, $job->refresh()->status);
        $this->get(route('operator.websites.show', $site['website']))->assertOk()
            ->assertSee('akismet/akismet.php → 5.4')
            ->assertSee(__('operator.updates.target_version_unavailable'));
    }

    /** Report a changed inventory for the site, as the Connector would. */
    private function reportInventory(array $site, callable $change): void
    {
        $inventory = $this->inventoryPayload();
        $change($inventory);
        $this->withHeaders($this->connectorHeaders($site))->postJson(route('api.v1.connector.inventory'), $inventory)->assertSuccessful();
        $site['website']->jobs()->delete();
    }
}
