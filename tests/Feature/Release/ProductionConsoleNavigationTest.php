<?php

namespace Tests\Feature\Release;

use App\Models\User;
use App\Operator\Permission;
use App\Release\ProductionOwnerProfile;
use App\Release\ProductionOwnerSurfaces;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Cache;
use Tests\Concerns\ActsAsOwner;
use Tests\Concerns\ThroughProductionGate;
use Tests\TestCase;

/**
 * Console navigation on the production_owner profile: the owner and operator sidebars show exactly the links whose
 * page the release gate lets through under the current configuration (ProductionOwnerProfile::allowsNavigation), so
 * no link ends in the gate's 404 and no reachable section is hidden. Every request goes through the real, enforcing
 * gate. Other profiles keep every link, as before.
 */
class ProductionConsoleNavigationTest extends TestCase
{
    use ActsAsOwner, RefreshDatabase, ThroughProductionGate;

    private const PASSWORD = 'staff-password-1234';

    /** Every owner sidebar link, in order, as a non-production profile shows them. */
    private const OWNER_LINKS = [
        '/owner', '/owner/customers', '/owner/withdrawals', '/owner/websites', '/owner/operators', '/owner/pricing', '/owner/coupons', '/owner/offers',
        '/owner/billing/invoice-intents', '/owner/billing/invoice-data', '/owner/billing/revenue-watch', '/owner/content', '/owner/seo', '/owner/system', '/owner/system/platform-updates',
        '/owner/privacy-requests', '/owner/settings/privacy-retention', '/owner/legal-documents', '/owner/monitoring',
        '/owner/infrastructure/platform-backups', '/owner/settings', '/owner/integrations', '/owner/dns/cloudflare',
    ];

    private const OPERATOR_LINKS = ['/operator', '/operator/websites', '/operator/backups', '/operator/security', '/operator/activity'];

    private const OPERATOR_PERMISSIONS = [Permission::WebsitesView, Permission::BackupsView, Permission::SecurityView, Permission::AuditView];

    public function test_other_profiles_keep_every_link(): void
    {
        $this->asOwner();
        $owner = $this->get(route('owner.dashboard'))->assertOk()->getContent();
        $this->assertSame(self::OWNER_LINKS, $this->navigationPaths($owner, __('owner.nav.label')));

        $operator = User::factory()->operator(Permission::cases())->create();
        $page = $this->actingAs($operator, 'operator')->get(route('operator.dashboard'))->assertOk()->getContent();
        $this->assertSame(self::OPERATOR_LINKS, $this->navigationPaths($page, __('operator.nav.label')));
    }

    public function test_the_owner_sidebar_shows_exactly_the_reachable_sections(): void
    {
        $this->configureProductionOwner();
        $owner = User::factory()->owner()->create(['email' => 'owner@example.com', 'password' => self::PASSWORD]);
        $this->signInThroughGate($owner, self::PASSWORD, 'owner');
        Cache::flush();

        foreach ([
            'default' => [['dashboard'], ['/owner']],
            'operators' => [['dashboard', 'operators_read'], ['/owner', '/owner/operators']],
            'every owner surface' => [['dashboard', 'customers_read', 'websites_read', 'operators_read'], ['/owner', '/owner/customers', '/owner/withdrawals', '/owner/websites', '/owner/operators']],
            'without the dashboard' => [['operators_read'], ['/owner/operators']],
            'unknown names open nothing' => [['dashboard', 'pricing', 'platform_backups_read', 'dns_read', 'system'], ['/owner']],
            'named sections follow the menu order' => [['coupons_read', 'dashboard', 'pricing_read', 'privacy_read'], ['/owner', '/owner/pricing', '/owner/coupons', '/owner/privacy-requests', '/owner/settings/privacy-retention']],
            'every section that can be named' => [array_keys(ProductionOwnerSurfaces::SURFACES), [
                '/owner', '/owner/customers', '/owner/withdrawals', '/owner/websites', '/owner/operators', '/owner/pricing', '/owner/coupons', '/owner/offers',
                '/owner/billing/invoice-intents', '/owner/billing/invoice-data', '/owner/billing/revenue-watch', '/owner/content', '/owner/seo', '/owner/system', '/owner/system/platform-updates',
                '/owner/privacy-requests', '/owner/settings/privacy-retention', '/owner/legal-documents', '/owner/monitoring', '/owner/settings', '/owner/integrations',
            ]],
        ] as $label => [$surfaces, $expected]) {
            config(['marketing_release.production_owner_surfaces' => $surfaces]);
            $page = $this->throughGate('GET', $expected[0])->assertOk()->getContent();
            $this->assertSame($expected, $this->navigationPaths($page, __('owner.nav.label')), $label);
            $this->assertSame(in_array('/owner', $expected, true), str_contains($page, 'href="'.route('owner.dashboard').'" class="rounded-sm"'), $label.': the logo links home only when home is reachable');
            $this->assertShownIffReachable(self::OWNER_LINKS, $expected, $label);
        }
    }

    public function test_the_operator_sidebar_shows_exactly_the_open_surfaces(): void
    {
        $configurations = [
            'websites' => ['websites_read', ['/operator', '/operator/websites', '/operator/activity']],
            'websites and backups' => ['websites_read,backups_read', ['/operator', '/operator/websites', '/operator/backups', '/operator/activity']],
            'every read surface' => ['websites_read,backups_read,security_read', self::OPERATOR_LINKS],
            'backups only' => ['backups_read', ['/operator/backups']],
            'actions do not add links' => ['websites_read,security_scan,backup_run,compat_check', ['/operator', '/operator/websites', '/operator/activity']],
        ];
        $emails = [];
        foreach (array_keys($configurations) as $i => $label) {
            $emails[] = "ops{$i}@example.com";
        }
        $this->configureProductionOwner([
            'marketing_release.production_operator_console_requested' => true,
            'marketing_release.production_operator_console_enabled' => true,
            'marketing_release.production_operator_emails' => implode(',', $emails),
            'marketing_release.production_operator_website_ids' => '123e4567-e89b-42d3-a456-0000000000aa',
        ]);

        $i = 0;
        foreach ($configurations as $label => [$surfaces, $expected]) {
            // A new surface list is a new console configuration: sign in again (here: another pinned operator).
            config(['marketing_release.production_operator_surfaces' => $surfaces]);
            $this->throughGate('POST', '/operator/logout');
            $operator = User::factory()->operator(self::OPERATOR_PERMISSIONS)->create(['email' => $emails[$i++], 'password' => self::PASSWORD]);
            $this->signInThroughGate($operator, self::PASSWORD, 'operator');
            Cache::flush();

            $page = $this->throughGate('GET', $expected[0])->assertOk()->getContent();
            $this->assertSame($expected, $this->navigationPaths($page, __('operator.nav.label')), $label);
            $this->assertShownIffReachable(self::OPERATOR_LINKS, $expected, $label);
        }
    }

    public function test_the_operator_sidebar_still_needs_the_permission(): void
    {
        $this->configureProductionOwner([
            'marketing_release.production_operator_console_requested' => true,
            'marketing_release.production_operator_console_enabled' => true,
            'marketing_release.production_operator_emails' => 'ops@example.com',
            'marketing_release.production_operator_surfaces' => 'websites_read,backups_read,security_read',
        ]);
        $operator = User::factory()->operator([Permission::WebsitesView])->create(['email' => 'ops@example.com', 'password' => self::PASSWORD]);
        $this->signInThroughGate($operator, self::PASSWORD, 'operator');

        $page = $this->throughGate('GET', '/operator')->assertOk()->getContent();
        $this->assertSame(['/operator', '/operator/websites'], $this->navigationPaths($page, __('operator.nav.label')));
    }

    public function test_navigation_answers_from_the_same_allowlists_as_the_gate(): void
    {
        $this->configureProductionOwner(['marketing_release.production_owner_surfaces' => ['dashboard', 'operators_read']]);
        $profile = app(ProductionOwnerProfile::class);

        $this->assertTrue($profile->allowsNavigation('owner.dashboard'));
        $this->assertTrue($profile->allowsNavigation('owner.operators.index'));
        $this->assertFalse($profile->allowsNavigation('owner.customers.index'));
        $this->assertFalse($profile->allowsNavigation('owner.system'));
        $this->assertFalse($profile->allowsNavigation('no.such.route'));
        // The console is closed: no operator link, the sign-in page included.
        $this->assertFalse($profile->allowsNavigation('operator.dashboard'));
        $this->assertFalse($profile->allowsNavigation('operator.login'));
        // The owner sign-in pages are always part of the profile.
        $this->assertTrue($profile->allowsNavigation('owner.login'));
    }

    /**
     * Each candidate link is shown if and only if following it does not end in the gate's 404.
     *
     * @param  list<string>  $candidates
     * @param  list<string>  $shown
     */
    private function assertShownIffReachable(array $candidates, array $shown, string $label): void
    {
        foreach ($candidates as $path) {
            $response = $this->throughGate('GET', $path);
            if (in_array($path, $shown, true)) {
                $this->assertNotSame(404, $response->getStatusCode(), "{$label}: shown link {$path} must not be a 404");
                $response->assertOk();
            } else {
                $this->assertGateClosed($response, "{$label}: hidden link {$path}");
            }
        }
    }
}
