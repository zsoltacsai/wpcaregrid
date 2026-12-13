<?php

namespace Tests\Feature\Operator;

use App\Backups\BackupPolicy;
use App\Connector\JobStatus;
use App\Connector\JobType;
use App\Connector\RequestUpdate;
use App\Http\Controllers\Operator\UpdateController;
use App\Models\UpdateVerification;
use App\Models\User;
use App\Models\Website;
use App\Models\WebsiteEvent;
use App\Models\WebsiteJob;
use App\Operator\Permission;
use App\Operator\Refusal;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\Route;
use Symfony\Component\HttpKernel\Exception\HttpException;
use Tests\Concerns\EnforcesCsrf;
use Tests\Concerns\OperatesConsole;
use Tests\Concerns\ThroughProductionGate;
use Tests\TestCase;

/**
 * The update_run operator surface on production (docs/REMOTE_UPDATES_PLAN.md 2.5): closed by default, only for the
 * listed websites, only with operator updates.run, and never without the pre-update backup the policy requires.
 * Every request goes through the real, enforcing release gate.
 */
class ProductionOperatorUpdateRunTest extends TestCase
{
    use EnforcesCsrf, OperatesConsole, RefreshDatabase, ThroughProductionGate;

    private const PASSWORD = 'operator-password-123';

    private const PINNED = 'ops@example.com';

    private const CURRENT_SURFACES = 'websites_read,backups_read,security_read,security_scan,backup_run';

    private const PLUGIN = ['kind' => 'plugin', 'target' => 'akismet/akismet.php', 'offered_version' => '5.4'];

    private Website $listed;

    private Website $other;

    protected function setUp(): void
    {
        parent::setUp();
        $this->setUpBackups(['manual' => true, 'pre_update_backup' => true]);
        $this->listed = $this->consoleSite()['website'];
        $this->other = $this->consoleSite('https://other-customer.example')['website'];
        $this->configureProductionOwner([
            'marketing_release.production_operator_console_requested' => true,
            'marketing_release.production_operator_console_enabled' => true,
            'marketing_release.production_operator_emails' => self::PINNED,
            'marketing_release.production_operator_surfaces' => self::CURRENT_SURFACES.',update_run',
            'marketing_release.production_operator_website_ids' => $this->listed->uuid,
        ]);
    }

    protected function tearDown(): void
    {
        $this->tearDownBackups();
        parent::tearDown();
    }

    private function signedInOperator(array $permissions = [Permission::WebsitesView, Permission::UpdatesView, Permission::UpdatesRun, Permission::BackupsView]): User
    {
        $operator = User::factory()->operator($permissions)->create(['email' => self::PINNED, 'password' => self::PASSWORD]);
        $this->signInThroughGate($operator, self::PASSWORD, 'operator');
        Cache::flush();

        return $operator;
    }

    private function updatePath(Website $website): string
    {
        return '/operator/websites/'.$website->uuid.'/updates';
    }

    private function hasUpdateForm(string $html, Website $website): bool
    {
        return str_contains($html, 'action="'.route('operator.websites.updates.store', $website).'"');
    }

    public function test_the_route_keeps_its_permission_throttle_and_web_stack(): void
    {
        $route = Route::getRoutes()->getByName('operator.websites.updates.store');
        $this->assertContains('can:operator.updates.run', $route->gatherMiddleware());
        $this->assertContains('throttle:operator-update', $route->gatherMiddleware());
        $this->assertContains('web', $route->gatherMiddleware());
    }

    public function test_the_listed_website_updates_only_with_the_pre_update_backup(): void
    {
        $operator = $this->signedInOperator();

        $page = $this->throughGate('GET', '/operator/websites/'.$this->listed->uuid)->assertOk()->getContent();
        $this->assertTrue($this->hasUpdateForm($page, $this->listed));

        $this->throughGate('POST', $this->updatePath($this->listed), self::PLUGIN)
            ->assertRedirect()
            ->assertSessionHas('status', __('operator.updates.queued_after_backup'));

        $job = WebsiteJob::where('type', JobType::UpdatePlugin)->sole();
        $this->assertSame($this->listed->id, $job->website_id);
        $this->assertSame('operator:'.$operator->id, $job->requested_by);
        $this->assertNotNull($job->backup_id, 'the update waits for its pre-update backup');
    }

    public function test_a_policy_without_a_pre_update_backup_is_refused_in_production(): void
    {
        $this->setUpBackups(['manual' => true, 'pre_update_backup' => false]);
        $this->signedInOperator();

        $page = $this->throughGate('GET', '/operator/websites/'.$this->listed->uuid)->assertOk()->getContent();
        $this->assertFalse($this->hasUpdateForm($page, $this->listed), 'no button without the pre-update backup');

        $this->throughGate('POST', $this->updatePath($this->listed), self::PLUGIN)
            ->assertRedirect()
            ->assertSessionHas('operator_error', Refusal::flash('PRE_UPDATE_BACKUP_NOT_REQUIRED'));
        $this->assertSame('permission', Refusal::kind('PRE_UPDATE_BACKUP_NOT_REQUIRED'));
        $this->assertSame(0, WebsiteJob::count(), 'no update and no backup job');
        $this->assertSame(0, $this->listed->backups()->count());
    }

    public function test_a_probono_website_is_refused_with_nothing_queued(): void
    {
        $this->listed->subscription->forceFill(['internal_plan' => 'probono'])->save();
        $this->signedInOperator();

        $this->throughGate('POST', $this->updatePath($this->listed), self::PLUGIN)
            ->assertRedirect()
            ->assertSessionHas('operator_error', Refusal::flash('PRE_UPDATE_BACKUP_NOT_REQUIRED'));
        $this->assertSame(0, WebsiteJob::count());
        $this->assertSame(0, $this->listed->backups()->count());
    }

    public function test_a_website_that_is_not_listed_is_a_404_and_nothing_is_queued(): void
    {
        $this->signedInOperator();

        $this->assertGateClosed($this->throughGate('POST', $this->updatePath($this->other), self::PLUGIN), 'other website');
        $this->assertGateClosed($this->throughGate('POST', '/operator/websites/123e4567-e89b-42d3-a456-0000000000ff/updates', self::PLUGIN), 'unknown website');
        $page = $this->throughGate('GET', '/operator/websites/'.$this->other->uuid)->assertOk()->getContent();
        $this->assertFalse($this->hasUpdateForm($page, $this->other));
        $this->assertSame(0, WebsiteJob::count());
    }

    public function test_the_surface_list_production_runs_today_keeps_updates_closed(): void
    {
        config(['marketing_release.production_operator_surfaces' => self::CURRENT_SURFACES]);
        $this->signedInOperator();

        $page = $this->throughGate('GET', '/operator/websites/'.$this->listed->uuid)->assertOk()->getContent();
        $this->assertFalse($this->hasUpdateForm($page, $this->listed));
        $this->assertGateClosed($this->throughGate('POST', $this->updatePath($this->listed), self::PLUGIN));
        $this->assertGateClosed($this->throughGate('POST', $this->updatePath($this->listed).'/'.'123e4567-e89b-42d3-a456-000000000001/close-unknown'));
        $this->assertSame(0, WebsiteJob::count());
    }

    public function test_updates_need_the_explicit_updates_run_permission(): void
    {
        $this->signedInOperator([Permission::WebsitesView, Permission::UpdatesView]);

        $page = $this->throughGate('GET', '/operator/websites/'.$this->listed->uuid)->assertOk()->getContent();
        $this->assertFalse($this->hasUpdateForm($page, $this->listed));
        $this->assertSame(403, $this->throughGate('POST', $this->updatePath($this->listed), self::PLUGIN)->getStatusCode());
        $this->assertSame(0, WebsiteJob::count());
    }

    public function test_a_safety_switch_that_is_not_off_closes_the_whole_console(): void
    {
        $this->signedInOperator();
        config(['security.remediation.enabled' => true]);

        $this->assertGateClosed($this->throughGate('POST', $this->updatePath($this->listed), self::PLUGIN));
        $this->assertSame(0, WebsiteJob::count());
    }

    public function test_the_controller_checks_the_website_list_again(): void
    {
        $operator = User::factory()->operator([Permission::UpdatesRun])->create(['email' => self::PINNED]);
        $request = Request::create($this->updatePath($this->other), 'POST', self::PLUGIN);
        $request->setUserResolver(fn () => $operator);
        try {
            app(UpdateController::class)->store($request, $this->other, app(RequestUpdate::class), app(BackupPolicy::class));
            $this->fail('the controller queued an update for a website that is not listed');
        } catch (HttpException $e) {
            $this->assertSame(404, $e->getStatusCode());
        }
        $this->assertSame(0, WebsiteJob::count());
    }

    public function test_the_update_needs_the_csrf_token(): void
    {
        $this->signedInOperator();
        $this->enforceCsrf();

        $this->assertSame(419, $this->throughGate('POST', $this->updatePath($this->listed), self::PLUGIN)->getStatusCode());
        $this->assertSame(0, WebsiteJob::count());
        $this->assertSame(0, WebsiteEvent::where('event', 'like', 'update.%')->count());
    }

    public function test_the_manual_check_path_follows_the_surface_and_the_website_list(): void
    {
        $this->signedInOperator();
        $job = $this->listed->jobs()->create(['type' => JobType::UpdatePlugin, 'payload' => ['plugin' => 'akismet/akismet.php'], 'status' => JobStatus::Success, 'requested_by' => 'operator:1']);
        $path = fn (Website $website, string $uuid) => $this->updatePath($website).'/'.$uuid.'/verification';

        $this->throughGate('POST', $path($this->listed, $job->uuid), ['checks' => ['homepage' => 'passed']])->assertRedirect()->assertSessionHas('status');
        $this->assertSame(1, UpdateVerification::count());

        $this->assertGateClosed($this->throughGate('POST', $path($this->other, $job->uuid), ['checks' => ['homepage' => 'passed']]), 'other website');
        config(['marketing_release.production_operator_surfaces' => self::CURRENT_SURFACES]);
        $this->assertGateClosed($this->throughGate('POST', $path($this->listed, $job->uuid), ['checks' => ['homepage' => 'passed']]), 'surface closed');
        $this->assertSame(1, UpdateVerification::count());
    }
}
