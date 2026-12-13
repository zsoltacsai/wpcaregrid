<?php

namespace Tests\Feature\Operator;

use App\Connector\JobStatus;
use App\Connector\JobType;
use App\Models\WebsiteEvent;
use App\Models\WebsiteJob;
use App\Operator\Permission;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Tests\Concerns\OperatesConsole;
use Tests\TestCase;

/** An update with no reported result is "outcome unknown": never re-run, read-only checks queued once, closed by an operator. */
class UnknownUpdateOutcomeTest extends TestCase
{
    use OperatesConsole, RefreshDatabase;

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

    private const PLUGIN = ['kind' => 'plugin', 'target' => 'akismet/akismet.php', 'offered_version' => '5.4'];

    /** @return array{0: array, 1: WebsiteJob} */
    private function deliveredUpdate(): array
    {
        $site = $this->consoleSite();
        $this->asOperator();
        $this->post(route('operator.websites.updates.store', $site['website']), self::PLUGIN)->assertSessionHas('status');
        $job = WebsiteJob::sole();
        $this->pollJobs($site);

        return [$site, $job->refresh()];
    }

    private function readOnlyPair(): int
    {
        return WebsiteJob::whereIn('type', [JobType::GetInventory, JobType::SiteHealth])->whereIn('status', [JobStatus::Queued, JobStatus::Delivered])->count();
    }

    public function test_an_interrupted_update_is_unknown_not_failed_and_queues_exactly_one_read_only_pair(): void
    {
        [$site, $job] = $this->deliveredUpdate();

        $this->reportJob($site, $job, 'failed', 'JOB_INTERRUPTED', [], ['code' => 'JOB_INTERRUPTED', 'message' => 'Interrupted.'])->assertSuccessful();
        // The same result again changes nothing.
        $this->reportJob($site, $job, 'failed', 'JOB_INTERRUPTED', [], ['code' => 'JOB_INTERRUPTED', 'message' => 'Interrupted.'])->assertSuccessful();

        $this->assertSame(1, WebsiteEvent::where('event', 'update.outcome_unknown')->count());
        $this->assertSame(0, WebsiteEvent::whereIn('event', ['update.failed', 'update.completed'])->count());
        $this->assertSame(1, WebsiteJob::where('type', JobType::GetInventory)->count());
        $this->assertSame(1, WebsiteJob::where('type', JobType::SiteHealth)->count());
        $this->assertSame(1, WebsiteJob::whereIn('type', [JobType::UpdatePlugin, JobType::UpdateTheme, JobType::UpdateCore])->count(), 'the update is never re-run');
    }

    public function test_an_expired_update_is_unknown_and_queues_one_pair_without_rerunning(): void
    {
        [$site, $job] = $this->deliveredUpdate();
        $job->forceFill(['attempts' => config('connector.max_job_attempts')])->save();

        $this->pollJobs($site);
        $this->pollJobs($site);

        $this->assertSame(JobStatus::Expired, $job->refresh()->status);
        $this->assertSame(1, WebsiteEvent::where('event', 'update.outcome_unknown')->count());
        $this->assertSame(0, WebsiteEvent::where('event', 'update.failed')->count());
        $this->assertSame(1, WebsiteJob::where('type', JobType::GetInventory)->count());
        $this->assertSame(1, WebsiteJob::whereIn('type', [JobType::UpdatePlugin])->count());
    }

    public function test_an_already_queued_pair_is_not_duplicated(): void
    {
        [$site, $job] = $this->deliveredUpdate();
        $this->post(route('operator.websites.compatibility-check', $site['website']));
        $before = $this->readOnlyPair();

        $this->reportJob($site, $job, 'failed', 'JOB_INTERRUPTED', [], ['code' => 'JOB_INTERRUPTED', 'message' => 'x'])->assertSuccessful();

        $this->assertGreaterThan(0, $before);
        $this->assertSame($before, $this->readOnlyPair());
    }

    public function test_a_new_update_for_the_same_target_is_refused_until_an_operator_closes_the_unknown_outcome(): void
    {
        [$site, $job] = $this->deliveredUpdate();
        $this->reportJob($site, $job, 'failed', 'JOB_INTERRUPTED', [], ['code' => 'JOB_INTERRUPTED', 'message' => 'x'])->assertSuccessful();

        $this->post(route('operator.websites.updates.store', $site['website']), self::PLUGIN)
            ->assertSessionHas('operator_error', fn ($e) => $e['code'] === 'UPDATE_OUTCOME_UNRESOLVED');
        $this->assertSame(1, WebsiteJob::where('type', JobType::UpdatePlugin)->count());

        $this->get(route('operator.websites.show', $site['website']))->assertOk()
            ->assertSee(__('operator.updates.unknown_title'))
            ->assertSee(__('operator.updates.unknown_close'));

        $this->post(route('operator.websites.updates.close-unknown', [$site['website'], $job->uuid]))->assertSessionHas('status');
        $this->assertSame(1, WebsiteEvent::where('event', 'update.outcome_closed')->count());

        $this->post(route('operator.websites.updates.store', $site['website']), self::PLUGIN);
        $this->assertNotSame('UPDATE_OUTCOME_UNRESOLVED', session('operator_error')['code'] ?? null);
        $this->get(route('operator.websites.show', $site['website']))->assertOk()->assertDontSee(__('operator.updates.unknown_close'));
    }

    public function test_closing_needs_updates_run_and_only_works_on_the_own_website(): void
    {
        [$site, $job] = $this->deliveredUpdate();
        $this->reportJob($site, $job, 'failed', 'JOB_INTERRUPTED', [], ['code' => 'JOB_INTERRUPTED', 'message' => 'x'])->assertSuccessful();

        $this->asOperator([Permission::WebsitesView, Permission::UpdatesView]);
        $this->post(route('operator.websites.updates.close-unknown', [$site['website'], $job->uuid]))->assertForbidden();
        $this->assertSame(0, WebsiteEvent::where('event', 'update.outcome_closed')->count());

        // Another website cannot close this site's unknown outcome.
        $other = $this->consoleSite('https://other.example');
        $this->asOperator();
        $this->post(route('operator.websites.updates.close-unknown', [$other['website'], $job->uuid]))->assertSessionHas('operator_error');
        $this->assertSame(0, WebsiteEvent::where('event', 'update.outcome_closed')->count());

        // A job that is not an open unknown outcome cannot be "closed".
        $this->post(route('operator.websites.updates.close-unknown', [$site['website'], '00000000-0000-4000-8000-000000000000']))->assertSessionHas('operator_error');
    }

    public function test_a_failed_update_with_a_reported_error_stays_failed(): void
    {
        [$site, $job] = $this->deliveredUpdate();
        $this->reportJob($site, $job, 'failed', 'PLUGIN_UPDATE_FAILED', [], ['code' => 'PLUGIN_UPDATE_FAILED', 'message' => 'x'])->assertSuccessful();

        $this->assertSame(1, WebsiteEvent::where('event', 'update.failed')->count());
        $this->assertSame(0, WebsiteEvent::where('event', 'update.outcome_unknown')->count());
    }

    public function test_the_stage_the_connector_reported_is_shown_to_the_operator(): void
    {
        [$site, $job] = $this->deliveredUpdate();
        $this->reportJob($site, $job, 'failed', 'JOB_INTERRUPTED', [], ['code' => 'JOB_INTERRUPTED', 'message' => 'x', 'details' => ['stage' => 'upgrading', 'maintenance_file_present' => true]])->assertSuccessful();

        $this->get(route('operator.websites.show', $site['website']))->assertOk()
            ->assertSee(__('operator.updates.unknown_stage.upgrading'))
            ->assertSee(__('operator.updates.unknown_maintenance'));
    }
}
