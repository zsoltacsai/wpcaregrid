<?php

namespace Tests\Feature;

use App\Http\Middleware\MarketingOnlyReleaseGate;
use App\Release\ProductionOperatorConsole;
use Dotenv\Dotenv;
use Dotenv\Exception\InvalidFileException;
use Illuminate\Contracts\Http\Kernel as HttpKernel;
use Illuminate\Contracts\Routing\ResponseFactory;
use Illuminate\Http\Request;
use Illuminate\Routing\Route;
use Illuminate\Support\Facades\DB;
use Mockery;
use Symfony\Component\HttpFoundation\Response;
use Tests\TestCase;

/**
 * The operator console gate on the production_owner profile (docs/PRODUCTION_OPERATOR_CONSOLE.md), tested at the
 * global release gate exactly like ProductionOwnerProfileTest and ProductionPilotTest. The identity pin, MFA and
 * per-route permissions are tested with the real routes in Tests\Feature\Operator\ProductionOperatorConsoleIdentityTest.
 */
class ProductionOperatorConsoleTest extends TestCase
{
    /**
     * Every operator route, classified. A new operator route fails test_every_operator_route_is_classified until it
     * is added here, and stays a 404 on production until it is also added to a surface in ProductionOperatorConsole.
     */
    private const ROUTES = [
        'GET operator/login' => 'auth',
        'POST operator/login' => 'auth',
        'GET operator/mfa' => 'auth',
        'POST operator/mfa' => 'auth',
        'GET operator/mfa/setup' => 'auth',
        'POST operator/mfa/setup' => 'auth',
        'GET operator/mfa/recovery-codes' => 'auth',
        'POST operator/logout' => 'auth',

        'GET operator' => 'websites_read',
        'GET operator/websites' => 'websites_read',
        'GET operator/websites/{website}' => 'websites_read',
        'GET operator/websites/{website}/monitoring' => 'websites_read',
        'GET operator/activity' => 'websites_read',

        'GET operator/backups' => 'backups_read',

        'GET operator/security' => 'security_read',
        'GET operator/websites/{website}/security' => 'security_read',
        'GET operator/websites/{website}/security/incidents/{securityIncident}' => 'security_read',

        'POST operator/websites/{website}/security/scans' => 'security_scan',
        'POST operator/websites/{website}/backups' => 'backup_run',
        'POST operator/websites/{website}/compatibility-check' => 'compat_check',
        'POST operator/websites/{website}/backups/{backup}/download/{object}' => 'backup_download',
        'POST operator/websites/{website}/security/triage' => 'security_triage',

        // Never opened by this gate, whatever the configuration.
        'POST operator/websites/{website}/pairing-code' => 'never',
        'POST operator/websites/{website}/disconnect' => 'never',
        'POST operator/websites/{website}/updates' => 'update_run',
        'POST operator/websites/{website}/updates/{job}/close-unknown' => 'update_run',
        'POST operator/websites/{website}/updates/{job}/verification' => 'update_run',
        'GET operator/websites/{website}/backups/{backup}/restore' => 'never',
        'POST operator/websites/{website}/backups/{backup}/restore' => 'never',
        'POST operator/websites/{website}/admin-access' => 'never',
        'GET operator/websites/{website}/admin-access/full-admin' => 'never',
        'POST operator/websites/{website}/admin-access/full-admin' => 'never',
        'POST operator/websites/{website}/admin-access/{adminAccessRequest}/revoke' => 'never',
        'POST operator/websites/{website}/security/scans/{securityScan}/cancel' => 'never',
        'POST operator/websites/{website}/security/findings/{securityFinding}/status' => 'never',
        'POST operator/websites/{website}/security/findings/{securityFinding}/remediations' => 'never',
        'POST operator/websites/{website}/security/quarantines/{securityQuarantine}/restore' => 'never',
        'POST operator/websites/{website}/security/incidents' => 'never',
        'POST operator/websites/{website}/security/incidents/{securityIncident}/status' => 'never',
        'POST operator/websites/{website}/security/incidents/{securityIncident}/notes' => 'never',
        'POST operator/websites/{website}/security/incidents/{securityIncident}/backup' => 'never',
        'POST operator/websites/{website}/security/incidents/{securityIncident}/admin-access' => 'never',
    ];

    /** The surface list production runs with before compat_check and backup_download existed: it must open exactly what it opened. */
    private const ALL_SURFACES = 'websites_read,backups_read,security_read,security_scan,backup_run';

    private const EVERY_SURFACE = self::ALL_SURFACES.',compat_check,backup_download,security_triage,update_run';

    private const LISTED_WEBSITE = '123e4567-e89b-42d3-a456-000000000001';

    private const OTHER_WEBSITE = '123e4567-e89b-42d3-a456-0000000000ff';

    private const METHODS = ['GET', 'HEAD', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS'];

    protected function setUp(): void
    {
        parent::setUp();
        app(ResponseFactory::class);
        config([
            'marketing_release.profile' => 'production_owner',
            'marketing_release.enforcement_mode' => 'enforced',
            'marketing_release.production_owner_enabled' => true,
            'marketing_release.production_owner_email' => 'owner@example.com',
            'marketing_release.production_owner_db_uuid_sha256' => hash('sha256', 'production-uuid'),
            'marketing_release.production_pilot_enabled' => false,
            'marketing_release.production_operator_console_requested' => true,
            'marketing_release.production_operator_console_enabled' => true,
            'marketing_release.production_operator_emails' => 'ops@example.com',
            'marketing_release.production_operator_surfaces' => self::ALL_SURFACES,
            // The website of every concrete action path below (its first route parameter).
            'marketing_release.production_operator_website_ids' => self::LISTED_WEBSITE,
            'marketing_release.production_operator_session_epoch' => '0',
            'security.remediation.enabled' => false, 'admin_access.operator_full_admin' => false, 'backup.restore.enabled' => false,
            'app.env' => 'production', 'app.deployment_environment' => 'production',
            'app.url' => 'https://wpcaregrid.com', 'app.debug' => false,
            'database.default' => 'mysql', 'database.connections.mysql.host' => '127.0.0.1',
            'database.connections.mysql.port' => '3308', 'database.connections.mysql.database' => 'wpcg_prod_main',
            'database.connections.mysql.url' => null, 'database.connections.mysql.unix_socket' => '',
            'session.secure' => true, 'session.http_only' => true, 'session.same_site' => 'lax', 'session.driver' => 'database', 'staff_mfa.required' => true,
        ]);
    }

    private function probe(?object $row = null): void
    {
        $connection = Mockery::mock();
        $expect = $connection->shouldReceive('selectOne')->with('SELECT @@server_uuid AS server_uuid, DATABASE() AS database_name, @@port AS server_port');
        if ($row instanceof \Throwable) {
            $expect->andThrow($row);
        } else {
            $expect->andReturn($row ?? (object) ['server_uuid' => 'production-uuid', 'database_name' => 'wpcg_prod_main', 'server_port' => 3308]);
        }
        DB::shouldReceive('connection')->with('mysql')->andReturn($connection);
    }

    private function gate(string $path, string $method = 'GET', array $parameters = [], array $server = []): Response
    {
        $scheme = ($server['HTTPS'] ?? 'on') === 'off' ? 'http' : 'https';
        $request = Request::create($scheme.'://'.($server['HTTP_HOST'] ?? 'wpcaregrid.com').$path, $method, $parameters, server: array_merge([
            'REMOTE_ADDR' => '203.0.113.10', 'HTTP_HOST' => 'wpcaregrid.com', 'HTTPS' => 'on',
        ], $server));

        return (new MarketingOnlyReleaseGate(false))->handle($request, fn () => response('', 204));
    }

    /** A concrete path for a route URI: each parameter becomes its own UUID (all route keys are UUIDs). */
    private static function concrete(string $uri): string
    {
        $n = 0;

        return '/'.preg_replace_callback('~\{[^}]+\}~', static function () use (&$n, $uri): string {
            $n++;
            if ($n === 3 && str_contains($uri, '/download/')) {
                return 'files';
            }

            return sprintf('123e4567-e89b-42d3-a456-%012d', $n);
        }, $uri);
    }

    /** @return array<string, list<string>> concrete path => the methods (HEAD included for GET) open under $surfaces */
    private static function expectedOpen(array $surfaces): array
    {
        $open = [];
        foreach (self::ROUTES as $key => $class) {
            [$method, $uri] = explode(' ', $key, 2);
            $path = self::concrete($uri);
            $open[$path] ??= [];
            if ($class === 'auth' || in_array($class, $surfaces, true)) {
                array_push($open[$path], ...($method === 'GET' ? ['GET', 'HEAD'] : [$method]));
            }
        }

        return $open;
    }

    /** Every classified route × every method answers exactly as the surface set says. */
    private function assertMatrix(array $surfaces, string $label): void
    {
        foreach (self::expectedOpen($surfaces) as $path => $methods) {
            foreach (self::METHODS as $method) {
                $expected = in_array($method, $methods, true) ? 204 : 404;
                $this->assertSame($expected, $this->gate($path, $method)->getStatusCode(), "{$label}: {$method} {$path}");
            }
        }
    }

    public function test_every_operator_route_is_classified(): void
    {
        $actual = [];
        /** @var Route $route */
        foreach (app('router')->getRoutes() as $route) {
            if ($route->uri() !== 'operator' && ! str_starts_with($route->uri(), 'operator/')) {
                continue;
            }
            foreach (array_diff($route->methods(), ['HEAD']) as $method) {
                $actual[] = $method.' '.$route->uri();
            }
        }
        $expected = array_keys(self::ROUTES);
        sort($actual);
        sort($expected);
        $this->assertSame($expected, $actual, 'Classify every new operator route in this test (open surface or never).');
        $this->assertCount(42, $actual);
    }

    public function test_the_registry_matches_the_classification_exactly(): void
    {
        // Every surface pattern opens exactly the classified routes of its name and nothing else.
        foreach (ProductionOperatorConsole::SURFACES as $name => $methods) {
            $classified = array_keys(array_filter(self::ROUTES, fn (string $class): bool => $class === $name));
            $this->assertNotSame([], $classified, $name);
            $this->assertCount(count($classified), [...$methods['GET'], ...$methods['POST']], $name);
            foreach ($classified as $key) {
                [$method, $uri] = explode(' ', $key, 2);
                $hits = array_filter($methods[$method], fn (string $pattern): bool => preg_match($pattern, self::concrete($uri)) === 1);
                $this->assertCount(1, $hits, "{$name}: {$key}");
            }
            foreach ($methods as $patterns) {
                foreach ($patterns as $pattern) {
                    $this->assertMatchesRegularExpression('/^~\^\/operator.*\$~D$/', $pattern, 'anchored, no wildcard');
                    $this->assertStringNotContainsString('.*', $pattern);
                    $this->assertStringNotContainsString('[^/]', $pattern);
                }
            }
        }
        $this->assertSame(['auth', 'websites_read', 'backups_read', 'security_read', 'security_scan', 'backup_run', 'backup_download', 'compat_check', 'update_run', 'security_triage'], array_keys(ProductionOperatorConsole::SURFACES));
        $this->assertSame(['security_scan', 'backup_run', 'compat_check', 'backup_download', 'security_triage', 'update_run'], ProductionOperatorConsole::ACTION_SURFACES);
    }

    public function test_the_console_is_closed_by_default_for_every_route_and_method(): void
    {
        $this->probe();
        config(['marketing_release.production_operator_console_enabled' => false, 'marketing_release.production_operator_console_requested' => false]);
        foreach (self::expectedOpen([]) as $path => $methods) {
            foreach (self::METHODS as $method) {
                $this->assertSame(404, $this->gate($path, $method)->getStatusCode(), "flag off: {$method} {$path}");
            }
        }
    }

    public function test_the_real_config_defaults_keep_the_console_closed(): void
    {
        $config = $this->loadConfig([]);
        $this->assertFalse($config['production_operator_console_requested']);
        $this->assertFalse($config['production_operator_console_enabled']);
        $this->assertNull($config['production_operator_surfaces']);
        $this->assertNull($config['production_operator_emails']);
        $this->assertNull($config['production_operator_website_ids']);
        $this->assertSame('0', $config['production_operator_session_epoch']);

        // The values .env.example ships (blank lists, epoch 0) keep it closed as well.
        $shipped = $this->loadConfig(['PRODUCTION_OPERATOR_CONSOLE_ENABLED' => 'false', 'PRODUCTION_OPERATOR_SURFACES' => '',
            'PRODUCTION_OPERATOR_EMAILS' => '', 'PRODUCTION_OPERATOR_WEBSITE_IDS' => '', 'PRODUCTION_OPERATOR_SESSION_EPOCH' => '0']);
        $this->assertFalse($shipped['production_operator_console_requested']);
        $this->assertFalse($shipped['production_operator_console_enabled']);
        $this->assertSame(['', '', '', '0'], [$shipped['production_operator_surfaces'], $shipped['production_operator_emails'],
            $shipped['production_operator_website_ids'], $shipped['production_operator_session_epoch']]);
    }

    public function test_the_action_surfaces_act_only_on_the_listed_websites(): void
    {
        $this->probe();
        $scan = fn (string $id): string => '/operator/websites/'.$id.'/security/scans';
        $backup = fn (string $id): string => '/operator/websites/'.$id.'/backups';
        $console = app(ProductionOperatorConsole::class);

        foreach ([self::LISTED_WEBSITE, strtoupper(self::LISTED_WEBSITE)] as $id) {
            $this->assertSame(204, $this->gate($scan($id), 'POST')->getStatusCode(), $id);
            $this->assertSame(204, $this->gate($backup($id), 'POST')->getStatusCode(), $id);
        }
        $this->assertSame(404, $this->gate($scan(self::OTHER_WEBSITE), 'POST')->getStatusCode());
        $this->assertSame(404, $this->gate($backup(self::OTHER_WEBSITE), 'POST')->getStatusCode());
        // Read pages of other websites stay open: the list scopes actions only.
        $this->assertSame(204, $this->gate('/operator/websites/'.self::OTHER_WEBSITE)->getStatusCode());
        $this->assertSame([], $console->actionScopeProblems());

        // Two listed websites, written with blanks and capitals.
        config(['marketing_release.production_operator_website_ids' => ' '.strtoupper(self::OTHER_WEBSITE).' , '.self::LISTED_WEBSITE]);
        $this->assertSame(204, $this->gate($scan(self::OTHER_WEBSITE), 'POST')->getStatusCode());

        config(['marketing_release.production_operator_website_ids' => null]);
        $this->assertSame(['operator_website_ids_missing'], $console->actionScopeProblems());
        $this->assertSame(404, $this->gate($scan(self::LISTED_WEBSITE), 'POST')->getStatusCode());
        foreach (['' => 'operator_website_ids_missing', self::LISTED_WEBSITE.',' => 'operator_website_ids_invalid',
            self::LISTED_WEBSITE.',not-a-uuid' => 'operator_website_ids_invalid', '123e4567' => 'operator_website_ids_invalid'] as $value => $code) {
            config(['marketing_release.production_operator_website_ids' => $value]);
            $this->assertSame([$code], $console->actionScopeProblems(), var_export($value, true));
            $this->assertSame(404, $this->gate($scan(self::LISTED_WEBSITE), 'POST')->getStatusCode(), var_export($value, true));
            $this->assertSame(404, $this->gate($backup(self::LISTED_WEBSITE), 'POST')->getStatusCode(), var_export($value, true));
            // The rest of the console stays open.
            $this->assertSame(204, $this->gate('/operator')->getStatusCode());
            $this->assertSame(204, $this->gate('/operator/login', 'POST')->getStatusCode());
        }
        foreach ([true, ['x']] as $value) {
            config(['marketing_release.production_operator_website_ids' => $value]);
            $this->assertSame(['operator_website_ids_invalid'], $console->actionScopeProblems());
            $this->assertSame(404, $this->gate($scan(self::LISTED_WEBSITE), 'POST')->getStatusCode());
        }

        // Without an action surface named, the list is not needed.
        config(['marketing_release.production_operator_website_ids' => '', 'marketing_release.production_operator_surfaces' => 'websites_read']);
        $this->assertSame([], $console->actionScopeProblems());
    }

    /** A blank in an unquoted .env value is a Dotenv syntax error (500 at boot), not a closed console: the docs say so. */
    public function test_the_documented_env_spelling_parses_and_a_blank_does_not(): void
    {
        $this->assertSame(['PRODUCTION_OPERATOR_SURFACES' => ''], Dotenv::parse("PRODUCTION_OPERATOR_SURFACES=\n"));
        $this->assertSame(['PRODUCTION_OPERATOR_SURFACES' => 'websites_read,backups_read'], Dotenv::parse("PRODUCTION_OPERATOR_SURFACES=websites_read,backups_read\n"));
        $this->assertSame([], ProductionOperatorConsole::parseSurfaces(Dotenv::parse("PRODUCTION_OPERATOR_SURFACES=\"\"\n")['PRODUCTION_OPERATOR_SURFACES']));
        // A quoted list with a blank reaches the application and closes the console.
        $quoted = Dotenv::parse("PRODUCTION_OPERATOR_SURFACES=\"websites_read, backups_read\"\n")['PRODUCTION_OPERATOR_SURFACES'];
        $this->assertNull(ProductionOperatorConsole::parseSurfaces($quoted));
        $this->expectException(InvalidFileException::class);
        Dotenv::parse("PRODUCTION_OPERATOR_SURFACES=websites_read, backups_read\n");
    }

    public function test_without_surfaces_only_the_sign_in_pages_open(): void
    {
        $this->probe();
        foreach ([null, ''] as $value) {
            config(['marketing_release.production_operator_surfaces' => $value]);
            $this->assertSame(['auth'], app(ProductionOperatorConsole::class)->surfaces());
            $this->assertMatrix([], var_export($value, true));
        }
        // Naming the sign-in surface is allowed and changes nothing.
        config(['marketing_release.production_operator_surfaces' => 'auth']);
        $this->assertMatrix([], 'auth');
    }

    public function test_each_surface_opens_exactly_its_routes_and_methods(): void
    {
        $this->probe();
        foreach (array_diff(array_keys(ProductionOperatorConsole::SURFACES), ['auth']) as $surface) {
            config(['marketing_release.production_operator_surfaces' => $surface]);
            $this->assertMatrix([$surface], $surface);
        }
        config(['marketing_release.production_operator_surfaces' => self::ALL_SURFACES]);
        $this->assertMatrix(explode(',', self::ALL_SURFACES), 'the list production runs with');
        config(['marketing_release.production_operator_surfaces' => self::EVERY_SURFACE]);
        $this->assertMatrix(explode(',', self::EVERY_SURFACE), 'all');
    }

    public function test_the_compatibility_check_opens_only_when_named_and_only_for_listed_websites(): void
    {
        $this->probe();
        $check = fn (string $id): string => '/operator/websites/'.$id.'/compatibility-check';

        // Unchanged default: the surface list production already runs with keeps the check closed.
        $this->assertSame(404, $this->gate($check(self::LISTED_WEBSITE), 'POST')->getStatusCode());

        config(['marketing_release.production_operator_surfaces' => 'websites_read,compat_check']);
        foreach ([self::LISTED_WEBSITE, strtoupper(self::LISTED_WEBSITE)] as $id) {
            $this->assertSame(204, $this->gate($check($id), 'POST')->getStatusCode(), $id);
        }
        $this->assertSame(404, $this->gate($check(self::OTHER_WEBSITE), 'POST')->getStatusCode(), 'a website that is not listed');
        foreach (['GET', 'HEAD', 'PUT', 'PATCH', 'DELETE', 'OPTIONS'] as $method) {
            $this->assertSame(404, $this->gate($check(self::LISTED_WEBSITE), $method)->getStatusCode(), $method);
        }
        // It opens nothing else: the scan and backup actions stay closed.
        $this->assertSame(404, $this->gate(self::concrete('operator/websites/{website}/security/scans'), 'POST')->getStatusCode());
        $this->assertSame(404, $this->gate(self::concrete('operator/websites/{website}/backups'), 'POST')->getStatusCode());

        // Without a valid website list it stays closed (the rest of the console stays open).
        foreach (['', 'not-a-uuid'] as $ids) {
            config(['marketing_release.production_operator_website_ids' => $ids]);
            $this->assertSame(404, $this->gate($check(self::LISTED_WEBSITE), 'POST')->getStatusCode(), var_export($ids, true));
            $this->assertSame(204, $this->gate('/operator')->getStatusCode());
        }
        config(['marketing_release.production_operator_website_ids' => self::LISTED_WEBSITE]);

        // A misspelled name is an unknown surface: the whole console closes, as for every other name.
        foreach (['compat_checks', 'compatibility_check', 'Compat_check', 'compat-check'] as $name) {
            config(['marketing_release.production_operator_surfaces' => 'websites_read,'.$name]);
            $this->assertFalse(app(ProductionOperatorConsole::class)->enabled(), $name);
            $this->assertSame(404, $this->gate($check(self::LISTED_WEBSITE), 'POST')->getStatusCode(), $name);
            $this->assertSame(404, $this->gate('/operator')->getStatusCode(), $name);
        }
    }

    public function test_the_group_decision_opens_only_when_named_and_only_for_listed_websites(): void
    {
        $this->probe();
        $triage = fn (string $id): string => '/operator/websites/'.$id.'/security/triage';
        $single = self::concrete('operator/websites/{website}/security/findings/{securityFinding}/status');

        // Closed by default: the list production runs with today (and every earlier one) keeps it a 404.
        foreach ([self::ALL_SURFACES, self::ALL_SURFACES.',compat_check', self::ALL_SURFACES.',compat_check,backup_download'] as $list) {
            config(['marketing_release.production_operator_surfaces' => $list]);
            $this->assertSame(404, $this->gate($triage(self::LISTED_WEBSITE), 'POST')->getStatusCode(), $list);
        }

        config(['marketing_release.production_operator_surfaces' => 'websites_read,security_read,security_triage']);
        foreach ([self::LISTED_WEBSITE, strtoupper(self::LISTED_WEBSITE)] as $id) {
            $this->assertSame(204, $this->gate($triage($id), 'POST')->getStatusCode(), $id);
        }
        $this->assertSame(404, $this->gate($triage(self::OTHER_WEBSITE), 'POST')->getStatusCode(), 'a website that is not listed');
        foreach (['GET', 'HEAD', 'PUT', 'PATCH', 'DELETE', 'OPTIONS'] as $method) {
            $this->assertSame(404, $this->gate($triage(self::LISTED_WEBSITE), $method)->getStatusCode(), $method);
        }
        // It opens nothing else: single finding decisions, remediation, incidents and scans stay closed.
        $this->assertSame(404, $this->gate($single, 'POST')->getStatusCode());
        foreach (['security/findings/{securityFinding}/remediations', 'security/incidents', 'security/scans', 'backups'] as $suffix) {
            $this->assertSame(404, $this->gate(self::concrete('operator/websites/{website}/'.$suffix), 'POST')->getStatusCode(), $suffix);
        }

        // Without a valid website list it stays closed (the rest of the console stays open).
        foreach (['', 'not-a-uuid'] as $ids) {
            config(['marketing_release.production_operator_website_ids' => $ids]);
            $this->assertNotSame([], app(ProductionOperatorConsole::class)->actionScopeProblems());
            $this->assertSame(404, $this->gate($triage(self::LISTED_WEBSITE), 'POST')->getStatusCode(), var_export($ids, true));
            $this->assertSame(204, $this->gate('/operator')->getStatusCode());
        }
        config(['marketing_release.production_operator_website_ids' => self::LISTED_WEBSITE]);

        // A misspelled name is an unknown surface: the whole console closes.
        foreach (['security_triages', 'triage', 'Security_triage', 'security-triage', 'findings_triage'] as $name) {
            config(['marketing_release.production_operator_surfaces' => 'websites_read,'.$name]);
            $this->assertFalse(app(ProductionOperatorConsole::class)->enabled(), $name);
            $this->assertSame(404, $this->gate($triage(self::LISTED_WEBSITE), 'POST')->getStatusCode(), $name);
            $this->assertSame(404, $this->gate('/operator')->getStatusCode(), $name);
        }
    }

    public function test_scan_and_backup_run_are_separate_surfaces(): void
    {
        $this->probe();
        $scan = self::concrete('operator/websites/{website}/security/scans');
        $backup = self::concrete('operator/websites/{website}/backups');
        config(['marketing_release.production_operator_surfaces' => 'websites_read,backups_read,security_read']);
        $this->assertSame(404, $this->gate($scan, 'POST')->getStatusCode());
        $this->assertSame(404, $this->gate($backup, 'POST')->getStatusCode());
        config(['marketing_release.production_operator_surfaces' => 'security_scan']);
        $this->assertSame(204, $this->gate($scan, 'POST')->getStatusCode());
        $this->assertSame(404, $this->gate($backup, 'POST')->getStatusCode());
        config(['marketing_release.production_operator_surfaces' => 'backup_run']);
        $this->assertSame(404, $this->gate($scan, 'POST')->getStatusCode());
        $this->assertSame(204, $this->gate($backup, 'POST')->getStatusCode());
        config(['marketing_release.production_operator_surfaces' => 'compat_check']);
        $this->assertSame(404, $this->gate($scan, 'POST')->getStatusCode());
        $this->assertSame(404, $this->gate($backup, 'POST')->getStatusCode());
    }

    public function test_siblings_and_malformed_paths_stay_closed_with_every_surface_open(): void
    {
        $this->probe();
        config(['marketing_release.production_operator_surfaces' => self::EVERY_SURFACE]);
        $uuid = '123e4567-e89b-42d3-a456-000000000001';
        foreach ([
            '/operator/', '/operator/websites/', '/operator/websites/not-a-uuid', '/operator/websites/1',
            '/operator/websites/'.$uuid.'/', '/operator/websites/'.$uuid.'/monitoring/extra', '/operator/websites/'.$uuid.'/backups/'.$uuid,
            '/operator/websites/'.$uuid.'/security/incidents/not-a-uuid', '/operator/websites/'.$uuid.'/security/scans/'.$uuid,
            '/operator/monitoring', '/operator/login/extra', '/operator/mfa/recovery-codes/1', '/OPERATOR', '/Operator/login',
            '/operator/websites/'.$uuid.'%2Fbackups', '/operator/./websites', '/operator/../owner', '/operator//websites',
            '/operator/websites/'.$uuid.'/admin-access/full-admin', '/operator/websites/'.$uuid.'/backups/'.$uuid.'/restore',
            '/operator/websites/'.$uuid.'/compatibility-check/', '/operator/websites/'.$uuid.'/compatibility-check/'.$uuid,
            '/operator/websites/'.$uuid.'/compatibility', '/operator/websites/not-a-uuid/compatibility-check',
            '/operator/websites/'.$uuid.'/security/triage/', '/operator/websites/'.$uuid.'/security/triage/'.$uuid,
            '/operator/websites/'.$uuid.'/security/findings/triage', '/operator/websites/not-a-uuid/security/triage',
            '/operator/websites/'.$uuid.'/security/findings/'.$uuid.'/status',
        ] as $path) {
            foreach (['GET', 'POST'] as $method) {
                $this->assertSame(404, $this->gate($path, $method)->getStatusCode(), "{$method} {$path}");
            }
        }
    }

    public function test_every_precondition_closes_the_whole_console(): void
    {
        $this->probe();
        $scan = self::concrete('operator/websites/{website}/security/scans');
        foreach ([
            'marketing_release.production_operator_console_enabled' => [false, null, 'true', 1],
            'security.remediation.enabled' => [true, 'off', null, 0],
            'admin_access.operator_full_admin' => [true, 'off', null],
            'backup.restore.enabled' => [true, 'off', null],
            'staff_mfa.required' => [false, 'true', null],
            'marketing_release.production_operator_emails' => [null, '', ' ', 'ops@example.com,', 'ops@example.com,not-an-email', 'not-an-email', true, ['ops@example.com']],
            'marketing_release.production_operator_surfaces' => [
                'websites_read,restore', 'websites_read, backups_read', 'Websites_read', 'websites_read,,backups_read',
                'websites_read,websites_read', ',websites_read', 'websites_read,', '"websites_read"', 'websites_read backups_read',
                'activity_read', 'backups_run', '*', 'all', true, ['websites_read'],
            ],
            'marketing_release.production_operator_session_epoch' => [null, '', ' 1', '1 ', '-1', '01', '1.0', 'x', '12345678901', true, -1],
        ] as $key => $values) {
            foreach ($values as $value) {
                $original = config($key);
                config([$key => $value]);
                $label = $key.'='.var_export($value, true);
                $this->assertFalse(app(ProductionOperatorConsole::class)->enabled(), $label);
                $this->assertSame([], app(ProductionOperatorConsole::class)->surfaces(), $label);
                foreach ([['/operator/login', 'GET'], ['/operator/login', 'POST'], ['/operator', 'GET'], ['/operator/backups', 'GET'], [$scan, 'POST']] as [$path, $method]) {
                    $this->assertSame(404, $this->gate($path, $method)->getStatusCode(), "{$label}: {$method} {$path}");
                }
                config([$key => $original]);
            }
        }
        $this->assertSame(204, $this->gate('/operator/login')->getStatusCode());
        $this->assertSame(204, $this->gate($scan, 'POST')->getStatusCode());
    }

    public function test_the_problem_codes_name_each_cause_without_values(): void
    {
        $console = app(ProductionOperatorConsole::class);
        $this->assertSame([], $console->featureProblems());
        config(['security.remediation.enabled' => true, 'admin_access.operator_full_admin' => 'off', 'backup.restore.enabled' => true,
            'staff_mfa.required' => false, 'marketing_release.production_operator_emails' => '',
            'marketing_release.production_operator_surfaces' => 'websites_read,restore']);
        $this->assertSame(['security_remediation_not_off', 'operator_full_admin_not_off', 'backup_restore_not_off', 'staff_mfa_not_required',
            'operator_emails_missing', 'operator_surface_unknown'], $console->featureProblems());
        config(['marketing_release.production_operator_emails' => 'secret-person@example.com,broken', 'marketing_release.production_operator_surfaces' => 'A']);
        $problems = $console->featureProblems();
        $this->assertContains('operator_emails_invalid', $problems);
        $this->assertContains('operator_surfaces_malformed', $problems);
        $this->assertStringNotContainsString('secret-person', implode(',', $problems));
    }

    public function test_the_gate_identity_checks_still_apply_to_the_console(): void
    {
        $this->probe();
        foreach ([['HTTP_HOST' => 'staging-next.wpcaregrid.com'], ['HTTP_X_FORWARDED_FOR' => '203.0.113.10'], ['HTTP_FORWARDED' => 'host=wpcaregrid.com'],
            ['HTTP_X_FORWARDED_HOST' => 'wpcaregrid.com'], ['HTTP_X_FORWARDED_PROTO' => 'https'], ['HTTP_X_HTTP_METHOD_OVERRIDE' => 'POST'], ['HTTPS' => 'off']] as $i => $server) {
            $this->assertSame(404, $this->gate('/operator/login', 'GET', [], $server)->getStatusCode(), 'case '.$i);
            $this->assertSame(404, $this->gate('/operator', 'GET', [], $server)->getStatusCode(), 'case '.$i);
        }
        foreach (['marketing_release.production_owner_enabled' => false, 'marketing_release.production_owner_email' => '', 'app.debug' => true,
            'app.url' => 'https://staging-next.wpcaregrid.com', 'session.driver' => 'file', 'database.connections.mysql.port' => '3306'] as $key => $value) {
            $original = config($key);
            config([$key => $value]);
            $this->assertSame(404, $this->gate('/operator/login')->getStatusCode(), $key);
            config([$key => $original]);
        }
    }

    public function test_method_overrides_never_reach_an_operator_route(): void
    {
        $this->probe();
        Request::enableHttpMethodParameterOverride();
        $scan = self::concrete('operator/websites/{website}/security/scans');
        foreach (['PUT', 'PATCH', 'DELETE'] as $override) {
            foreach (['/operator/login', '/operator/logout', $scan] as $path) {
                $this->assertSame(404, $this->gate($path, 'POST', ['_method' => $override])->getStatusCode(), "{$override} {$path}");
            }
        }
    }

    public function test_a_wrong_live_database_closes_the_console(): void
    {
        $this->probe((object) ['server_uuid' => 'foreign', 'database_name' => 'wpcg_prod_main', 'server_port' => 3308]);
        $this->assertSame(404, $this->gate('/operator/login')->getStatusCode());
    }

    public function test_a_failing_database_probe_closes_the_console(): void
    {
        $this->probe(new \RuntimeException('no database'));
        $this->assertSame(404, $this->gate('/operator')->getStatusCode());
    }

    public function test_the_console_is_inert_when_the_production_owner_profile_is_not_eligible(): void
    {
        $env = ['PRODUCTION_OPERATOR_CONSOLE_ENABLED' => 'true', 'PRODUCTION_OPERATOR_SURFACES' => 'websites_read', 'PRODUCTION_OPERATOR_EMAILS' => 'ops@example.com'];
        $config = $this->loadConfig($env);
        $this->assertTrue($config['production_operator_console_requested']);
        $this->assertFalse($config['production_operator_console_enabled'], 'the testing identity is not production_owner');

        $eligible = ['MARKETING_RELEASE_PROFILE' => 'production_owner', 'PRODUCTION_OWNER_ACCESS_ENABLED' => 'true', 'APP_ENV' => 'production',
            'CAREGRID_DEPLOYMENT_ENV' => 'production', 'APP_URL' => 'https://wpcaregrid.com', 'APP_DEBUG' => 'false',
            'MARKETING_RELEASE_ENFORCEMENT_MODE' => 'enforced', 'DB_CONNECTION' => 'mysql', 'DB_HOST' => '127.0.0.1', 'DB_PORT' => '3308', 'DB_DATABASE' => 'wpcg_prod_main'];
        $this->assertTrue($this->loadConfig($env + $eligible)['production_operator_console_enabled']);
        foreach (['true' => true, '1' => true, 'on' => true, 'yes' => true, 'TRUE' => true, 'false' => false, 'off' => false, 'no' => false, '0' => false, '' => false, 'enabled' => false, 'ture' => false] as $raw => $expected) {
            $this->assertSame($expected, $this->loadConfig(['PRODUCTION_OPERATOR_CONSOLE_ENABLED' => $raw] + $env + $eligible)['production_operator_console_enabled'], 'value '.$raw);
        }
        $this->assertFalse($this->loadConfig(['MARKETING_RELEASE_PROFILE' => 'staging_active'] + $env + $eligible)['production_operator_console_enabled']);
        $this->assertFalse($this->loadConfig(['DB_PORT' => '3306'] + $env + $eligible)['production_operator_console_enabled']);

        config(['marketing_release.production_owner_enabled' => false]);
        $this->assertSame(404, $this->gate('/operator/login')->getStatusCode());
    }

    public function test_the_pilot_and_owner_allowlists_are_unchanged_by_an_open_console(): void
    {
        $this->probe();
        config(['marketing_release.production_pilot_enabled' => true, 'marketing_release.production_pilot_emails' => ['pilot@example.com'],
            'services.stripe.secret' => 'sk_test_abc', 'services.stripe.key' => 'pk_test_abc', 'services.stripe.allow_live_mode' => false,
            'services.stripe.mode' => 'test', 'services.stripe.webhook_secret' => 'whsec_abc',
            'marketing_release.production_owner_surfaces' => ['dashboard']]);
        foreach ([['/login', 'GET'], ['/account', 'GET'], ['/stripe/webhook', 'POST'], ['/api/v1/connector/heartbeat', 'POST'], ['/owner', 'GET'], ['/owner/login', 'POST'], ['/staff/activate', 'POST']] as [$path, $method]) {
            $this->assertSame(204, $this->gate($path, $method)->getStatusCode(), "{$method} {$path}");
        }
        foreach ([['/owner/customers', 'GET'], ['/owner/operators', 'GET'], ['/owner/operators', 'POST'], ['/owner/operators/12/disable', 'POST'],
            ['/owner/integrations', 'GET'], ['/register', 'GET'], ['/account/websites/abc/updates', 'POST']] as [$path, $method]) {
            $this->assertSame(404, $this->gate($path, $method)->getStatusCode(), "{$method} {$path}");
        }
    }

    public function test_the_anonymous_dashboard_answers_the_guest_redirect_the_release_helper_expects(): void
    {
        $this->probe();
        config(['marketing_release.production_operator_surfaces' => 'websites_read']);
        $response = $this->throughRouter('/operator');
        $this->assertSame(302, $response->getStatusCode(), (string) $response->getContent());
        $this->assertSame(['https://wpcaregrid.com/operator/login'], $response->headers->all('location'));

        config(['marketing_release.production_operator_surfaces' => 'backups_read,security_read']);
        $this->assertSame(404, $this->throughRouter('/operator')->getStatusCode(), 'without websites_read the dashboard stays closed');
    }

    /** The release helper (2.1.40, PR #542) reads these names; they must not drift. */
    public function test_the_release_helper_contract_names_are_kept(): void
    {
        $config = (string) file_get_contents(config_path('marketing_release.php'));
        $source = (string) file_get_contents(app_path('Release/ProductionOperatorConsole.php'));
        $contract = ['console' => 'PRODUCTION_OPERATOR_CONSOLE_ENABLED', 'surfaces' => 'PRODUCTION_OPERATOR_SURFACES', 'dashboard' => 'websites_read'];
        $this->assertStringContainsString("'".$contract['console']."'", $config);
        $this->assertStringContainsString("'".$contract['surfaces']."'", $config);
        $this->assertStringContainsString("'PRODUCTION_OPERATOR_EMAILS'", $config);
        $this->assertStringContainsString("'".$contract['dashboard']."'", $source);
        $this->assertMatchesRegularExpression('/~\^\/operator\$~D/', $source);
        $this->assertContains('~^/operator$~D', ProductionOperatorConsole::SURFACES[$contract['dashboard']]['GET']);
        foreach (array_keys(ProductionOperatorConsole::SURFACES) as $name) {
            // The helper's canonical grammar for one surface name.
            $this->assertMatchesRegularExpression('/^[a-z][a-z0-9_]*$/D', $name);
        }

        $helper = base_path('scripts/deployment_backend_v2_1_40.py');
        if (! is_file($helper)) {
            return; // PR #542 not merged into this tree yet; the literals above are the pinned contract.
        }
        $python = (string) file_get_contents($helper);
        foreach (['OPERATOR_CONSOLE_ENV_KEY' => $contract['console'], 'OPERATOR_SURFACES_ENV_KEY' => $contract['surfaces'], 'OPERATOR_DASHBOARD_SURFACE' => $contract['dashboard']] as $constant => $expected) {
            $this->assertSame(1, preg_match('/^'.$constant.' = "([^"]+)"$/m', $python, $match), $constant);
            $this->assertSame($expected, $match[1], $constant);
        }
    }

    public function test_the_parsers_are_strict(): void
    {
        $this->assertSame([], ProductionOperatorConsole::parseSurfaces(null));
        $this->assertSame([], ProductionOperatorConsole::parseSurfaces(''));
        $this->assertSame(['websites_read', 'backups_read'], ProductionOperatorConsole::parseSurfaces('websites_read,backups_read'));
        foreach ([' websites_read', 'websites_read ', 'Websites_read', 'websites_read,,x', 'a,a', ',', 'a-b', true, false, 0, ['a']] as $malformed) {
            $this->assertNull(ProductionOperatorConsole::parseSurfaces($malformed), var_export($malformed, true));
        }

        $this->assertSame([], ProductionOperatorConsole::parseEmails(null));
        $this->assertSame([], ProductionOperatorConsole::parseEmails(''));
        $this->assertSame(['a@example.com', 'b@example.com'], ProductionOperatorConsole::parseEmails(' A@Example.com , b@example.com,a@example.com'));
        foreach (['a@example.com,', 'a@example.com,,b@example.com', 'nope', 'a@example.com,nope', true, ['a@example.com']] as $invalid) {
            $this->assertNull(ProductionOperatorConsole::parseEmails($invalid), var_export($invalid, true));
        }

        $this->assertSame([], ProductionOperatorConsole::parseWebsiteIds(null));
        $this->assertSame([], ProductionOperatorConsole::parseWebsiteIds(''));
        $this->assertSame([self::LISTED_WEBSITE], ProductionOperatorConsole::parseWebsiteIds(' '.strtoupper(self::LISTED_WEBSITE).','.self::LISTED_WEBSITE));
        foreach ([self::LISTED_WEBSITE.',', 'not-a-uuid', '{'.self::LISTED_WEBSITE.'}', true, [self::LISTED_WEBSITE]] as $invalid) {
            $this->assertNull(ProductionOperatorConsole::parseWebsiteIds($invalid), var_export($invalid, true));
        }

        foreach (['0' => '0', '7' => '7', '4294967296' => '4294967296'] as $raw => $expected) {
            $this->assertSame($expected, ProductionOperatorConsole::parseEpoch((string) $raw));
        }
        $this->assertSame('3', ProductionOperatorConsole::parseEpoch(3));
        foreach ([null, '', '01', '-1', ' 1', '1e3', '12345678901', true, -1, 1.5] as $invalid) {
            $this->assertNull(ProductionOperatorConsole::parseEpoch($invalid), var_export($invalid, true));
        }
    }

    /** Dispatch through the enforced gate and the real router (array session; the gate already checked the configuration). */
    private function throughRouter(string $path): Response
    {
        $request = Request::create('https://wpcaregrid.com'.$path, 'GET', server: ['REMOTE_ADDR' => '203.0.113.10', 'HTTP_HOST' => 'wpcaregrid.com', 'HTTPS' => 'on']);
        app()->instance('request', $request);
        app(HttpKernel::class); // registers the middleware groups (web) with the router

        return (new MarketingOnlyReleaseGate(false))->handle($request, function (Request $request) {
            config(['session.driver' => 'array']);

            return app('router')->dispatch($request);
        });
    }

    /** @param array<string, string> $values */
    private function loadConfig(array $values): array
    {
        // Every variable the file reads is cleared first: CI copies .env.example to .env, whose blank values would
        // otherwise reach this "nothing set" baseline as empty strings.
        $names = array_unique([...array_keys($values), 'PRODUCTION_OPERATOR_CONSOLE_ENABLED', 'PRODUCTION_OPERATOR_SURFACES', 'PRODUCTION_OPERATOR_EMAILS',
            'PRODUCTION_OPERATOR_WEBSITE_IDS', 'PRODUCTION_OPERATOR_SESSION_EPOCH',
            'MARKETING_RELEASE_PROFILE', 'PRODUCTION_OWNER_ACCESS_ENABLED', 'APP_ENV', 'CAREGRID_DEPLOYMENT_ENV', 'APP_URL', 'APP_DEBUG',
            'MARKETING_RELEASE_ENFORCEMENT_MODE', 'DB_CONNECTION', 'DB_HOST', 'DB_PORT', 'DB_DATABASE']);
        $previous = [];
        foreach ($names as $name) {
            $previous[$name] = [$_ENV[$name] ?? null, $_SERVER[$name] ?? null, getenv($name)];
            unset($_ENV[$name], $_SERVER[$name]);
            putenv($name);
            if (array_key_exists($name, $values)) {
                putenv($name.'='.$values[$name]);
                $_ENV[$name] = $_SERVER[$name] = $values[$name];
            }
        }
        try {
            return require config_path('marketing_release.php');
        } finally {
            foreach ($previous as $name => [$env, $server, $put]) {
                unset($_ENV[$name], $_SERVER[$name]);
                putenv($put === false ? $name : $name.'='.$put);
                if ($env !== null) {
                    $_ENV[$name] = $env;
                }
                if ($server !== null) {
                    $_SERVER[$name] = $server;
                }
            }
        }
    }
}
