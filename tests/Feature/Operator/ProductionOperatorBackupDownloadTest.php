<?php

namespace Tests\Feature\Operator;

use App\Backups\CustomerDownloads\DownloadResponseOutput;
use App\Backups\OperatorDownloads\OperatorBackupDownloads;
use App\Http\Controllers\Operator\BackupDownloadController;
use App\Models\AdminAuditEvent;
use App\Models\Backup;
use App\Models\User;
use App\Models\Website;
use App\Operator\Permission;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Cache;
use Symfony\Component\HttpKernel\Exception\HttpException;
use Tests\Concerns\EnforcesCsrf;
use Tests\Concerns\OperatesConsole;
use Tests\Concerns\ThroughProductionGate;
use Tests\TestCase;

/**
 * The backup_download operator surface on production (docs/PRODUCTION_OPERATOR_CONSOLE.md): an action surface like
 * backup_run, closed unless named, and only for the websites in PRODUCTION_OPERATOR_WEBSITE_IDS. It also needs the
 * explicit backups.download permission. Every request goes through the real, enforcing release gate.
 */
class ProductionOperatorBackupDownloadTest extends TestCase
{
    use EnforcesCsrf, OperatesConsole, RefreshDatabase, ThroughProductionGate;

    private const PASSWORD = 'operator-password-123';

    private const PINNED = 'ops@example.com';

    private const CURRENT_SURFACES = 'websites_read,backups_read,security_read,security_scan,backup_run,compat_check';

    private Website $listed;

    private Website $other;

    private Backup $listedBackup;

    private Backup $otherBackup;

    protected function setUp(): void
    {
        parent::setUp();
        $this->setUpBackups(['manual' => true]);
        $this->listed = $this->consoleSite()['website'];
        $this->other = $this->consoleSite('https://other-customer.example')['website'];
        $this->listedBackup = $this->verifiedBackup($this->listed);
        $this->otherBackup = $this->verifiedBackup($this->other);
        config(['backup.operator_downloads.enabled' => true]);
        $this->configureProductionOwner([
            'marketing_release.production_operator_console_requested' => true,
            'marketing_release.production_operator_console_enabled' => true,
            'marketing_release.production_operator_emails' => self::PINNED,
            'marketing_release.production_operator_surfaces' => self::CURRENT_SURFACES.',backup_download',
            'marketing_release.production_operator_website_ids' => $this->listed->uuid,
        ]);
    }

    protected function tearDown(): void
    {
        $this->tearDownBackups();
        parent::tearDown();
    }

    private function signedInOperator(array $permissions = [Permission::WebsitesView, Permission::BackupsView, Permission::BackupsDownload]): User
    {
        $operator = User::factory()->operator($permissions)->create(['email' => self::PINNED, 'password' => self::PASSWORD]);
        $this->signInThroughGate($operator, self::PASSWORD, 'operator');
        Cache::flush();

        return $operator;
    }

    private function path(Website $website, Backup $backup, string $object = 'files'): string
    {
        return '/operator/websites/'.$website->uuid.'/backups/'.$backup->uuid.'/download/'.$object;
    }

    private function hasForm(string $html, Website $website, Backup $backup): bool
    {
        return str_contains($html, 'action="'.route('operator.websites.backups.download', [$website, $backup, 'files']).'"');
    }

    public function test_the_listed_website_offers_and_serves_the_download_and_audits_it(): void
    {
        $operator = $this->signedInOperator();

        $page = $this->throughGate('GET', '/operator/websites/'.$this->listed->uuid)->assertOk()->getContent();
        $this->assertTrue($this->hasForm($page, $this->listed, $this->listedBackup));

        $response = $this->throughGate('POST', $this->path($this->listed, $this->listedBackup))->assertOk();
        $this->assertSame('FILES-'.$this->listedBackup->uuid, $response->streamedContent());
        $this->assertSame(['granted', 'completed'], AdminAuditEvent::orderBy('id')->where('event', 'like', 'operator.backup_download_%')->get()
            ->map(fn ($e) => substr($e->event, strlen('operator.backup_download_')))->all());
        $this->assertSame($operator->id, AdminAuditEvent::where('event', 'operator.backup_download_completed')->sole()->actor_user_id);
    }

    public function test_a_website_that_is_not_listed_is_a_404_for_the_page_button_and_the_post(): void
    {
        $this->signedInOperator();

        $this->assertGateClosed($this->throughGate('POST', $this->path($this->other, $this->otherBackup)), 'other website');
        $page = $this->throughGate('GET', '/operator/websites/'.$this->other->uuid)->assertOk()->getContent();
        $this->assertFalse($this->hasForm($page, $this->other, $this->otherBackup));
        $this->assertSame(0, AdminAuditEvent::where('event', 'like', 'operator.backup_download_%')->count());
    }

    public function test_the_surface_list_production_runs_today_keeps_the_download_closed(): void
    {
        config(['marketing_release.production_operator_surfaces' => self::CURRENT_SURFACES]);
        $this->signedInOperator();

        $page = $this->throughGate('GET', '/operator/websites/'.$this->listed->uuid)->assertOk()->getContent();
        $this->assertFalse($this->hasForm($page, $this->listed, $this->listedBackup));
        $this->assertGateClosed($this->throughGate('POST', $this->path($this->listed, $this->listedBackup)));
        $this->assertSame(0, AdminAuditEvent::where('event', 'like', 'operator.backup_download_%')->count());
    }

    public function test_the_open_surface_is_still_not_enough_without_the_permission(): void
    {
        $this->signedInOperator([Permission::WebsitesView, Permission::BackupsView, Permission::BackupsRun]);

        $page = $this->throughGate('GET', '/operator/websites/'.$this->listed->uuid)->assertOk()->getContent();
        $this->assertFalse($this->hasForm($page, $this->listed, $this->listedBackup));
        $this->throughGate('POST', $this->path($this->listed, $this->listedBackup))->assertForbidden();
    }

    public function test_only_the_three_fixed_objects_pass_the_gate(): void
    {
        $this->signedInOperator();

        foreach (['files.tar.gz', 'secrets', 'FILES', '..%2Ffiles', 'files/x'] as $object) {
            $this->assertGateClosed($this->throughGate('POST', $this->path($this->listed, $this->listedBackup, $object)), $object);
        }
        $this->assertGateClosed($this->throughGate('GET', $this->path($this->listed, $this->listedBackup)), 'GET never downloads');
    }

    public function test_the_download_needs_the_csrf_token(): void
    {
        $this->signedInOperator();
        $this->enforceCsrf();

        $this->assertSame(419, $this->throughGate('POST', $this->path($this->listed, $this->listedBackup))->getStatusCode());
        $this->assertSame(0, AdminAuditEvent::where('event', 'like', 'operator.backup_download_%')->count());
    }

    public function test_the_controller_checks_the_website_list_again(): void
    {
        $operator = User::factory()->operator([Permission::WebsitesView, Permission::BackupsView, Permission::BackupsDownload])->create(['email' => self::PINNED]);
        $request = Request::create($this->path($this->other, $this->otherBackup), 'POST');
        $request->setUserResolver(fn () => $operator);

        try {
            app(BackupDownloadController::class)->store($request, $this->other, $this->otherBackup, 'files', app(OperatorBackupDownloads::class), app(DownloadResponseOutput::class));
            $this->fail('the controller served a website that is not listed');
        } catch (HttpException $e) {
            $this->assertSame(404, $e->getStatusCode());
        }
        $this->assertSame(0, AdminAuditEvent::where('event', 'like', 'operator.backup_download_%')->count());
    }
}
