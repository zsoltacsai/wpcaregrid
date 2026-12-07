<?php

namespace Tests\Feature\Operator;

use App\Compatibility\RequestCompatibilityCheck;
use App\Connector\JobStatus;
use App\Connector\JobType;
use App\Http\Controllers\Operator\WebsiteController;
use App\Models\Connector;
use App\Models\User;
use App\Models\Website;
use App\Models\WebsiteEvent;
use App\Models\WebsiteJob;
use App\Operator\Permission;
use App\Websites\Actor;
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
 * The compat_check operator surface on production (docs/PRODUCTION_OPERATOR_CONSOLE.md): the website page offers the
 * compatibility check only while the surface is open for that website, the check uses the customer portal's own
 * service (GET_INVENTORY + SITE_HEALTH only), is audited, and any other website is the same empty 404 with nothing
 * queued. Every request goes through the real, enforcing release gate.
 */
class ProductionOperatorCompatibilityCheckTest extends TestCase
{
    use EnforcesCsrf, OperatesConsole, RefreshDatabase, ThroughProductionGate;

    private const PASSWORD = 'operator-password-123';

    private const PINNED = 'ops@example.com';

    /** The surface list production runs with before this change. */
    private const CURRENT_SURFACES = 'websites_read,backups_read,security_read,security_scan,backup_run';

    private Website $listed;

    private Website $other;

    protected function setUp(): void
    {
        parent::setUp();
        $this->setUpBackups(['manual' => true]);
        $this->listed = $this->consoleSite()['website'];
        $this->other = $this->consoleSite('https://other-customer.example')['website'];
        $this->configureProductionOwner([
            'marketing_release.production_operator_console_requested' => true,
            'marketing_release.production_operator_console_enabled' => true,
            'marketing_release.production_operator_emails' => self::PINNED,
            'marketing_release.production_operator_surfaces' => self::CURRENT_SURFACES.',compat_check',
            'marketing_release.production_operator_website_ids' => $this->listed->uuid,
        ]);
    }

    protected function tearDown(): void
    {
        $this->tearDownBackups();
        parent::tearDown();
    }

    private function signedInOperator(array $permissions = [Permission::WebsitesView, Permission::BackupsView, Permission::BackupsRun, Permission::SecurityView, Permission::SecurityScan]): User
    {
        $operator = User::factory()->operator($permissions)->create(['email' => self::PINNED, 'password' => self::PASSWORD]);
        $this->signInThroughGate($operator, self::PASSWORD, 'operator');
        Cache::flush(); // the sign-in steps used the throttles; each test starts with a fresh budget

        return $operator;
    }

    private function checkPath(Website $website): string
    {
        return '/operator/websites/'.$website->uuid.'/compatibility-check';
    }

    private function hasCheckForm(string $html, Website $website): bool
    {
        return str_contains($html, 'action="'.route('operator.websites.compatibility-check', $website).'"');
    }

    private function audits(Website $website)
    {
        return WebsiteEvent::where('website_id', $website->id)->where('event', 'compatibility.check_requested')->get();
    }

    public function test_the_route_keeps_its_permission_throttle_and_web_stack(): void
    {
        $route = Route::getRoutes()->getByName('operator.websites.compatibility-check');
        $this->assertSame(['POST'], $route->methods());
        $this->assertContains('can:operator.websites.view', $route->gatherMiddleware());
        $this->assertContains('throttle:operator-action', $route->gatherMiddleware());
        $this->assertContains('web', $route->gatherMiddleware(), 'CSRF and the session come from the web group');
    }

    public function test_the_listed_website_offers_the_check_and_it_queues_only_the_read_only_pair_once(): void
    {
        $operator = $this->signedInOperator();
        $this->listed->capabilitySnapshot->forceFill(['checked_at' => now()->subMinutes(10)])->save();

        $page = $this->throughGate('GET', '/operator/websites/'.$this->listed->uuid)->assertOk();
        $this->assertTrue($this->hasCheckForm($page->getContent(), $this->listed));
        $page->assertSee(__('operator.evidence.title'))
            ->assertSee(__('operator.evidence.states.dynamic_fresh'))
            ->assertSee(__('operator.evidence.backup_hint', ['minutes' => 5]))
            ->assertSee(__('operator.evidence.scan_hint', ['minutes' => 30]))
            ->assertSee(__('compatibility.operation_check_required'), false);

        $this->throughGate('POST', $this->checkPath($this->listed))
            ->assertRedirect(route('operator.websites.show', $this->listed))
            ->assertSessionHas('status', __('compatibility.check_requested'));

        $jobs = $this->listed->jobs()->orderBy('id')->get();
        $this->assertSame([JobType::GetInventory, JobType::SiteHealth], $jobs->pluck('type')->all());
        $this->assertSame(['operator:'.$operator->id], $jobs->pluck('requested_by')->unique()->values()->all());
        $this->assertSame(2, WebsiteJob::count(), 'nothing for any other website, no backup, update or scan');
        $audit = $this->audits($this->listed)->sole();
        $this->assertSame('operator:'.$operator->id, $audit->actor);
        $this->assertSame(Actor::OPERATOR, $audit->actor_type);
        $this->assertSame(['source' => 'operator'], $audit->data);

        // A second press while the check waits for the connector queues nothing and writes no audit row.
        $this->throughGate('POST', $this->checkPath($this->listed))->assertSessionHas('status', __('compatibility.check_pending'));
        $this->assertSame(2, WebsiteJob::count());
        $this->assertCount(1, $this->audits($this->listed));
        $this->throughGate('GET', '/operator/websites/'.$this->listed->uuid)->assertOk()->assertSee(__('operator.evidence.pending'));
    }

    public function test_fresh_evidence_is_shown_as_enough_for_a_backup(): void
    {
        $this->signedInOperator();
        $this->refreshCapabilityEvidence($this->listed);

        $this->throughGate('GET', '/operator/websites/'.$this->listed->uuid)->assertOk()
            ->assertSee(__('operator.evidence.states.operation_fresh'))
            ->assertSee(__('operator.evidence.ready'))
            ->assertDontSee(__('compatibility.operation_check_required'), false);
    }

    public function test_a_website_that_is_not_listed_is_a_404_and_nothing_is_queued(): void
    {
        $this->signedInOperator();

        $this->assertGateClosed($this->throughGate('POST', $this->checkPath($this->other)), 'other website');
        $this->assertGateClosed($this->throughGate('POST', '/operator/websites/123e4567-e89b-42d3-a456-0000000000ff/compatibility-check'), 'unknown website');
        // The read page of another website stays open (operators are cross-tenant staff), without the button.
        $page = $this->throughGate('GET', '/operator/websites/'.$this->other->uuid)->assertOk()->getContent();
        $this->assertFalse($this->hasCheckForm($page, $this->other));
        $this->assertSame(0, WebsiteJob::count());
        $this->assertSame(0, WebsiteEvent::where('event', 'compatibility.check_requested')->count());
    }

    public function test_the_controller_checks_the_website_list_again(): void
    {
        // Defence in depth behind the gate: the controller refuses a website that is not listed (404, nothing queued).
        $operator = User::factory()->operator([Permission::WebsitesView])->create(['email' => self::PINNED]);
        $request = Request::create('/operator/websites/'.$this->other->uuid.'/compatibility-check', 'POST');
        $request->setUserResolver(fn () => $operator);
        foreach ([$this->other, $this->listed] as $website) {
            $closed = $website->is($this->other) ? self::CURRENT_SURFACES.',compat_check' : self::CURRENT_SURFACES;
            config(['marketing_release.production_operator_surfaces' => $closed]);
            try {
                app(WebsiteController::class)->requestCompatibilityCheck($request, $website, app(RequestCompatibilityCheck::class));
                $this->fail('the controller queued a check for '.$website->url);
            } catch (HttpException $e) {
                $this->assertSame(404, $e->getStatusCode());
            }
        }
        $this->assertSame(0, WebsiteJob::count());
    }

    public function test_the_surface_list_production_runs_today_keeps_the_check_closed(): void
    {
        config(['marketing_release.production_operator_surfaces' => self::CURRENT_SURFACES]);
        $this->signedInOperator();

        $page = $this->throughGate('GET', '/operator/websites/'.$this->listed->uuid)->assertOk()->getContent();
        $this->assertFalse($this->hasCheckForm($page, $this->listed));
        $this->assertStringContainsString('action="'.route('operator.websites.backups.store', $this->listed).'"', $page, 'backup_run stays offered');
        $this->assertGateClosed($this->throughGate('POST', $this->checkPath($this->listed)));
        $this->assertSame(0, WebsiteJob::count());
    }

    public function test_closed_action_surfaces_hide_their_buttons_and_links(): void
    {
        config(['marketing_release.production_operator_surfaces' => 'websites_read,compat_check']);
        $this->signedInOperator();

        $page = $this->throughGate('GET', '/operator/websites/'.$this->listed->uuid)->assertOk()->getContent();
        $this->assertTrue($this->hasCheckForm($page, $this->listed));
        $this->assertStringNotContainsString('action="'.route('operator.websites.backups.store', $this->listed).'"', $page);
        $this->assertStringNotContainsString('action="'.route('operator.websites.security.scans.store', $this->listed).'"', $page);
        $this->assertStringNotContainsString('href="'.route('operator.websites.security', $this->listed).'"', $page);
        $this->assertStringContainsString('href="'.route('operator.websites.monitoring', $this->listed).'"', $page);
    }

    public function test_a_connector_that_is_not_active_is_refused_safely(): void
    {
        $this->signedInOperator();
        $this->listed->activeConnector->forceFill(['status' => Connector::REVOKED, 'revoked_at' => now()])->save();

        $page = $this->throughGate('GET', '/operator/websites/'.$this->listed->uuid)->assertOk()->getContent();
        $this->assertFalse($this->hasCheckForm($page, $this->listed), 'no button without an active connector');
        $this->throughGate('POST', $this->checkPath($this->listed))
            ->assertRedirect(route('operator.websites.show', $this->listed))
            ->assertSessionHas('compatibility_error', __('compatibility.check_unavailable'));
        $this->assertSame(0, WebsiteJob::count());
        $this->assertCount(0, $this->audits($this->listed));
    }

    public function test_the_check_needs_the_csrf_token(): void
    {
        $this->signedInOperator();
        $this->enforceCsrf();

        $this->assertSame(419, $this->throughGate('POST', $this->checkPath($this->listed))->getStatusCode());
        $this->assertSame(0, WebsiteJob::count());
    }

    public function test_jobs_already_queued_elsewhere_are_not_duplicated(): void
    {
        $this->signedInOperator();
        $this->listed->jobs()->create(['type' => JobType::GetInventory, 'payload' => [], 'status' => JobStatus::Delivered, 'requested_by' => 'customer:1']);

        $this->throughGate('POST', $this->checkPath($this->listed))->assertRedirect();

        $this->assertSame(1, $this->listed->jobs()->where('type', JobType::GetInventory)->count());
        $this->assertSame(1, $this->listed->jobs()->where('type', JobType::SiteHealth)->count());
    }
}
