<?php

namespace Tests\Feature\Operator;

use App\Http\Controllers\Operator\SecurityFindingController;
use App\Models\SecurityFinding;
use App\Models\SecurityRemediation;
use App\Models\User;
use App\Models\Website;
use App\Models\WebsiteEvent;
use App\Models\WebsiteJob;
use App\Operator\Permission;
use App\Security\Confidence;
use App\Security\FindingDecisions;
use App\Security\FindingStatus;
use App\Security\FindingType;
use App\Security\Severity;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\Route;
use Illuminate\Support\Str;
use Symfony\Component\HttpKernel\Exception\HttpException;
use Tests\Concerns\EnforcesCsrf;
use Tests\Concerns\OperatesConsole;
use Tests\Concerns\ThroughProductionGate;
use Tests\TestCase;

/**
 * The security_triage operator surface on production (docs/PRODUCTION_OPERATOR_CONSOLE.md): closed by default, opens
 * only the group decision path, only for the listed websites, only with security.manage, behind sign-in + MFA + CSRF.
 * Every request goes through the real, enforcing release gate.
 */
class ProductionOperatorSecurityTriageTest extends TestCase
{
    use EnforcesCsrf, OperatesConsole, RefreshDatabase, ThroughProductionGate;

    private const PASSWORD = 'operator-password-123';

    private const PINNED = 'ops@example.com';

    /** The surface list production runs with before this change. */
    private const CURRENT_SURFACES = 'websites_read,backups_read,security_read,security_scan,backup_run';

    private const IMAGE = 'IMAGE_PHP_TAG_IN_IMAGE_DATA';

    private Website $listed;

    private Website $other;

    protected function setUp(): void
    {
        parent::setUp();
        $this->setUpBackups(['manual' => true]);
        $this->listed = $this->consoleSite()['website'];
        $this->other = $this->consoleSite('https://other-customer.example')['website'];
        foreach ([$this->listed, $this->other] as $website) {
            foreach (['a', 'b', 'c'] as $name) {
                $this->finding($website, 'wp-content/uploads/2024/'.$name.'.jpg');
            }
            $this->finding($website, 'wp-content/uploads/shell.php', 'UPLOADS_EXECUTABLE_FILE', Severity::High, Confidence::Medium);
        }
        $this->configureProductionOwner([
            'marketing_release.production_operator_console_requested' => true,
            'marketing_release.production_operator_console_enabled' => true,
            'marketing_release.production_operator_emails' => self::PINNED,
            'marketing_release.production_operator_surfaces' => self::CURRENT_SURFACES.',security_triage',
            'marketing_release.production_operator_website_ids' => $this->listed->uuid,
        ]);
    }

    protected function tearDown(): void
    {
        $this->tearDownBackups();
        parent::tearDown();
    }

    private function finding(Website $website, string $path, string $code = self::IMAGE, Severity $severity = Severity::Low, Confidence $confidence = Confidence::Low): SecurityFinding
    {
        return SecurityFinding::create([
            'website_id' => $website->id, 'type' => FindingType::SuspiciousFile, 'code' => $code, 'severity' => $severity, 'confidence' => $confidence,
            'status' => FindingStatus::Open, 'title' => 'Suspicious file', 'component' => 'uploads', 'path' => $path,
            'fingerprint' => SecurityFinding::fingerprint(FindingType::SuspiciousFile, $code, 'uploads', $path),
            'evidence' => ['rules' => [$code], 'sha256' => hash('sha256', $path), 'size' => 2048],
            'occurrence_count' => 1, 'first_seen_at' => now(), 'last_seen_at' => now(),
        ]);
    }

    private function signedInOperator(array $permissions = [Permission::WebsitesView, Permission::SecurityView, Permission::SecurityManage]): User
    {
        $operator = User::factory()->operator($permissions)->create(['email' => self::PINNED, 'password' => self::PASSWORD]);
        $this->signInThroughGate($operator, self::PASSWORD, 'operator');
        Cache::flush(); // the sign-in steps used the throttles; each test starts with a fresh budget

        return $operator;
    }

    private function triagePath(Website $website): string
    {
        return '/operator/websites/'.$website->uuid.'/security/triage';
    }

    private function decision(int $count = 3): array
    {
        // The set digest the listed website's page shows for the code (FindingDecisions::groups()).
        $digest = collect(app(FindingDecisions::class)->groups($this->listed))->firstWhere('code', self::IMAGE)['digest'];

        return ['code' => self::IMAGE, 'status' => 'false_positive', 'reason' => 'JPEG noise in the media library, reviewed.', 'count' => $count, 'digest' => $digest, 'confirm' => '1'];
    }

    private function decided(Website $website): int
    {
        return $website->securityFindings()->whereIn('status', ['false_positive', 'ignored'])->count();
    }

    public function test_the_route_keeps_its_permission_throttle_and_web_stack(): void
    {
        $route = Route::getRoutes()->getByName('operator.websites.security.triage');
        $this->assertSame(['POST'], $route->methods());
        $this->assertContains('can:operator.security.manage', $route->gatherMiddleware());
        $this->assertContains('throttle:operator-action', $route->gatherMiddleware());
        $this->assertContains('web', $route->gatherMiddleware(), 'CSRF and the session come from the web group');
    }

    public function test_the_listed_website_offers_and_takes_the_group_decision(): void
    {
        $operator = $this->signedInOperator();

        $page = $this->throughGate('GET', '/operator/websites/'.$this->listed->uuid.'/security')->assertOk();
        $page->assertSee('action="'.route('operator.websites.security.triage', $this->listed).'"', false)->assertSee('Mark 3 findings');

        $this->throughGate('POST', $this->triagePath($this->listed), $this->decision())->assertRedirect()->assertSessionHas('status');

        $this->assertSame(3, $this->decided($this->listed));
        $this->assertSame(FindingStatus::Open, $this->listed->securityFindings()->where('code', 'UPLOADS_EXECUTABLE_FILE')->sole()->status);
        $this->assertSame(0, $this->decided($this->other));
        $audit = WebsiteEvent::where('event', 'security.finding_group_status')->sole();
        $this->assertSame([$this->listed->id, $operator->id, 3], [$audit->website_id, $audit->actor_user_id, $audit->data['count']]);
        $this->assertSame(0, WebsiteJob::count(), 'nothing is queued on the website');
        $this->assertSame(0, SecurityRemediation::count());
        $this->assertFalse(config('security.remediation.enabled'), 'works with remediation off (the console requires it off)');

        // The decision is shown with who made it.
        $this->throughGate('GET', '/operator/websites/'.$this->listed->uuid.'/security?status=false_positive')->assertOk()->assertSee(self::PINNED);
    }

    public function test_closed_by_default_with_the_surface_list_production_runs_today(): void
    {
        config(['marketing_release.production_operator_surfaces' => self::CURRENT_SURFACES]);
        $this->signedInOperator();

        $page = $this->throughGate('GET', '/operator/websites/'.$this->listed->uuid.'/security')->assertOk()->getContent();
        $this->assertStringNotContainsString('data-testid="finding-triage"', $page, 'no form for a path the gate refuses');
        $this->assertGateClosed($this->throughGate('POST', $this->triagePath($this->listed), $this->decision()));
        $this->assertSame(0, $this->decided($this->listed));
        $this->assertSame(0, WebsiteEvent::where('event', 'security.finding_group_status')->count());
    }

    public function test_a_website_that_is_not_listed_is_a_404_and_nothing_changes(): void
    {
        $this->signedInOperator();

        $this->assertGateClosed($this->throughGate('POST', $this->triagePath($this->other), $this->decision()), 'other website');
        $this->assertGateClosed($this->throughGate('POST', '/operator/websites/'.Str::uuid().'/security/triage', $this->decision()), 'unknown website');
        $page = $this->throughGate('GET', '/operator/websites/'.$this->other->uuid.'/security')->assertOk()->getContent();
        $this->assertStringNotContainsString('data-testid="finding-triage"', $page);
        $this->assertSame(0, $this->decided($this->other));
    }

    public function test_single_finding_decisions_stay_closed(): void
    {
        $this->signedInOperator();
        $finding = $this->listed->securityFindings()->where('code', 'UPLOADS_EXECUTABLE_FILE')->sole();

        $this->assertGateClosed($this->throughGate('POST', '/operator/websites/'.$this->listed->uuid.'/security/findings/'.$finding->uuid.'/status', ['status' => 'false_positive']));
        $this->assertSame(FindingStatus::Open, $finding->refresh()->status);
    }

    public function test_security_manage_is_required_behind_the_gate(): void
    {
        $this->signedInOperator([Permission::WebsitesView, Permission::SecurityView, Permission::SecurityScan]);

        $this->assertSame(403, $this->throughGate('POST', $this->triagePath($this->listed), $this->decision())->getStatusCode());
        $page = $this->throughGate('GET', '/operator/websites/'.$this->listed->uuid.'/security')->assertOk()->getContent();
        $this->assertStringNotContainsString('data-testid="finding-triage"', $page);
        $this->assertSame(0, $this->decided($this->listed));
    }

    public function test_an_anonymous_request_changes_nothing(): void
    {
        $this->throughGate('POST', $this->triagePath($this->listed), $this->decision())->assertRedirect(route('operator.login'));
        $this->assertSame(0, $this->decided($this->listed));
    }

    public function test_the_group_decision_needs_the_csrf_token(): void
    {
        $this->signedInOperator();
        $this->enforceCsrf();

        $this->assertSame(419, $this->throughGate('POST', $this->triagePath($this->listed), $this->decision())->getStatusCode());
        $this->assertSame(0, $this->decided($this->listed));
    }

    public function test_the_controller_checks_the_website_list_again(): void
    {
        // Defence in depth behind the gate: the controller refuses a website that is not listed (404, nothing changes).
        $operator = User::factory()->operator([Permission::SecurityManage])->create(['email' => self::PINNED]);
        foreach ([$this->other, $this->listed] as $website) {
            $request = Request::create($this->triagePath($website), 'POST', $this->decision());
            $request->setUserResolver(fn () => $operator);
            config(['marketing_release.production_operator_surfaces' => $website->is($this->other) ? self::CURRENT_SURFACES.',security_triage' : self::CURRENT_SURFACES]);
            try {
                app(SecurityFindingController::class)->triage($request, $website, app(FindingDecisions::class));
                $this->fail('the controller decided findings of '.$website->url);
            } catch (HttpException $e) {
                $this->assertSame(404, $e->getStatusCode());
            }
        }
        $this->assertSame(0, $this->decided($this->listed) + $this->decided($this->other));
    }
}
