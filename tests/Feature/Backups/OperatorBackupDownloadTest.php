<?php

namespace Tests\Feature\Backups;

use App\Backups\BackupObjectName;
use App\Backups\BackupStatus;
use App\Backups\BackupType;
use App\Backups\CustomerDownloads\BackupDownloadRefused;
use App\Backups\CustomerDownloads\DownloadResponseOutput;
use App\Backups\OperatorDownloads\OperatorBackupDownloads;
use App\Backups\Storage\BackupStorage;
use App\Backups\Storage\LocalStorage;
use App\Backups\Storage\S3Storage;
use App\Backups\Storage\StorageManager;
use App\Backups\Storage\Verification;
use App\Models\AdminAuditEvent;
use App\Models\Backup;
use App\Models\BackupObject;
use App\Models\BackupRestore;
use App\Models\User;
use App\Models\Website;
use App\Models\WebsiteEvent;
use App\Models\WebsiteJob;
use App\Operator\Permission;
use Aws\CommandInterface;
use Aws\MockHandler;
use Aws\Result;
use Aws\S3\S3Client;
use GuzzleHttp\Psr7\Utils;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Collection;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\File;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Facades\Route as Router;
use Tests\Concerns\OperatesConsole;
use Tests\TestCase;

/**
 * Internal operator download of stored backup objects (App\Backups\OperatorDownloads). Customers have no part in it.
 */
class OperatorBackupDownloadTest extends TestCase
{
    use OperatesConsole, RefreshDatabase;

    private const MIB = 1024 * 1024;

    private Website $website;

    private Backup $backup;

    protected function setUp(): void
    {
        parent::setUp();
        $this->setUpBackups(['manual' => true, 'restore' => true]);
        config(['backup.operator_downloads.enabled' => true, 'backup.operator_downloads.block_size' => self::MIB, 'backup.restore.enabled' => false]);
        $this->website = $this->consoleSite()['website'];
        $this->backup = $this->verifiedBackup($this->website);
    }

    protected function tearDown(): void
    {
        $this->tearDownBackups();
        parent::tearDown();
    }

    /** @param  list<Permission>  $extra */
    private function supportOperator(array $extra = [Permission::WebsitesView, Permission::BackupsView, Permission::BackupsDownload]): User
    {
        return $this->asOperator($extra);
    }

    private function url(?Website $website = null, ?Backup $backup = null, string $object = 'files'): string
    {
        return route('operator.websites.backups.download', [$website ?? $this->website, $backup ?? $this->backup, $object]);
    }

    /** Replace one stored object with other bytes and keep the verified record consistent. */
    private function storeObject(Backup $backup, string $name, string $bytes): void
    {
        file_put_contents($this->storageRoot.'/'.$backup->objectKey(BackupObjectName::from($name)), $bytes);
        $backup->objects()->where('name', $name)->update(['size' => strlen($bytes), 'received_bytes' => strlen($bytes), 'sha256' => hash('sha256', $bytes)]);
    }

    private function events(string $suffix): Collection
    {
        return AdminAuditEvent::where('event', 'operator.backup_download_'.$suffix)->get();
    }

    public function test_route_is_explicit_permission_throttled_and_never_part_of_the_standard_set(): void
    {
        $route = Router::getRoutes()->getByName('operator.websites.backups.download');
        $this->assertSame(['POST'], $route->methods());
        $this->assertContains('can:operator.backups.download', $route->gatherMiddleware());
        $this->assertContains('throttle:operator-download', $route->gatherMiddleware());
        $this->assertContains('web', $route->gatherMiddleware(), 'CSRF and the session come from the web group');
        $this->assertContains(Permission::BackupsDownload->value, Permission::values());
        $this->assertNotContains(Permission::BackupsDownload, Permission::standard());
        $this->assertSame('Download backup files (internal support)', Permission::BackupsDownload->label());
    }

    public function test_operator_with_the_permission_downloads_every_object_with_checksum_and_audit(): void
    {
        $operator = $this->supportOperator();

        foreach (['files', 'database', 'manifest'] as $name) {
            $stored = $this->backup->objects()->where('name', $name)->sole();
            $content = strtoupper($name).'-'.$this->backup->uuid;

            $response = $this->post($this->url(object: $name))->assertOk()
                ->assertHeader('Content-Type', 'application/octet-stream')
                ->assertHeader('Content-Length', (string) strlen($content))
                ->assertHeader('X-Backup-Object-SHA256', $stored->sha256)
                ->assertHeader('X-Content-Type-Options', 'nosniff');
            $this->assertStringContainsString('attachment; filename="backup-'.$this->backup->uuid.'-'.BackupObjectName::from($name)->filename().'"', $response->headers->get('Content-Disposition'));
            $this->assertStringContainsString('no-store', (string) $response->headers->get('Cache-Control'));
            $this->assertSame($content, $response->streamedContent());
            Cache::flush();
        }

        $this->assertCount(3, $this->events('granted'));
        $this->assertCount(3, $this->events('completed'));
        $this->assertCount(0, $this->events('refused'));
        $this->assertCount(0, $this->events('interrupted'));
        $done = $this->events('completed')->first();
        $this->assertSame($operator->id, $done->actor_user_id);
        $this->assertSame('operator', $done->actor_type);
        $this->assertSame('backup', $done->subject_type);
        $this->assertSame($this->backup->uuid, $done->subject_key);
        $this->assertEquals(['operator' => $operator->id, 'website' => $this->website->id, 'backup' => $this->backup->id, 'object' => 'files', 'bytes' => $done->data['size'], 'size' => $done->data['size']], $done->data);
        $this->assertSame(0, WebsiteJob::count(), 'a download queues nothing and restores nothing');
        $this->assertSame(0, WebsiteEvent::where('event', 'like', '%download%')->count(), 'no website event: customers see those');
    }

    public function test_a_large_object_streams_in_bounded_blocks_and_arrives_intact(): void
    {
        $this->supportOperator();
        $content = random_bytes((int) (2.5 * self::MIB) + 7);
        $this->storeObject($this->backup, 'files', $content);
        $recording = new RecordingLocalStorage($this->storageRoot);
        $manager = new StorageManager;
        $manager->set('local', $recording);
        $this->app->instance(StorageManager::class, $manager);

        $response = $this->post($this->url())->assertOk()->assertHeader('Content-Length', (string) strlen($content));
        $received = $response->streamedContent();

        $this->assertSame(hash('sha256', $content), hash('sha256', $received));
        $this->assertSame(strlen($content), strlen($received));
        $this->assertLessThanOrEqual(self::MIB, $recording->largestRead, 'storage is read in bounded blocks, never whole');
        $this->assertSame(3, $recording->reads);
        $this->assertSame(strlen($content), $this->events('completed')->sole()->data['bytes']);
    }

    public function test_a_changed_object_never_delivers_its_last_block(): void
    {
        $this->supportOperator();
        $content = str_repeat('A', (int) (2.5 * self::MIB));
        $this->storeObject($this->backup, 'files', $content);
        // Same size, different bytes: the verified checksum no longer matches what storage returns.
        file_put_contents($this->storageRoot.'/'.$this->backup->objectKey(BackupObjectName::Files), str_repeat('B', strlen($content)));

        $received = $this->post($this->url())->assertOk()->streamedContent();

        $this->assertLessThan(strlen($content), strlen($received), 'the download is visibly incomplete');
        $this->assertSame(2 * self::MIB, strlen($received), 'only blocks before the held-back final block were sent');
        $event = $this->events('interrupted')->sole();
        $this->assertSame('OBJECT_INTEGRITY_MISMATCH', $event->data['code']);
        $this->assertCount(0, $this->events('completed'));
    }

    public function test_a_truncated_storage_object_is_refused_as_a_size_mismatch(): void
    {
        $this->supportOperator();
        $this->storeObject($this->backup, 'files', str_repeat('A', 2 * self::MIB));
        file_put_contents($this->storageRoot.'/'.$this->backup->objectKey(BackupObjectName::Files), str_repeat('A', self::MIB + 10));

        $received = $this->post($this->url())->assertOk()->streamedContent();

        $this->assertLessThan(2 * self::MIB, strlen($received));
        $this->assertSame('OBJECT_SIZE_MISMATCH', $this->events('interrupted')->sole()->data['code']);
    }

    public function test_without_the_permission_nothing_is_offered_or_served(): void
    {
        $this->supportOperator([Permission::WebsitesView, Permission::BackupsView, Permission::BackupsRun, Permission::BackupsRestore, Permission::AuditView]);

        $page = $this->get(route('operator.websites.show', $this->website))->assertOk();
        $page->assertDontSee($this->url(), false)->assertDontSee(__('operator.backups.download_title'));
        $operator = auth('operator')->user();
        $this->post($this->url())->assertForbidden();

        // The route gate's refusal never reaches the service, but it is audited too: ids and a fixed code only.
        $this->assertCount(0, $this->events('granted'));
        $refused = $this->events('refused')->sole();
        $this->assertEquals(['operator' => $operator->id, 'website' => $this->website->id, 'backup' => $this->backup->id, 'object' => 'files', 'code' => 'NOT_AUTHORIZED'], $refused->data);
        $this->assertSame($this->backup->uuid, $refused->subject_key);
        $this->assertSame('operator', $refused->actor_type);
        // Looking at the website page (which asks the same gate through @can) writes nothing.
        $this->get(route('operator.websites.show', $this->website))->assertOk();
        $this->assertCount(1, $this->events('refused'));
    }

    public function test_every_permission_except_download_is_not_enough_and_download_alone_needs_backups_view(): void
    {
        $this->asOperator(array_values(array_filter(Permission::cases(), fn (Permission $p) => $p !== Permission::BackupsDownload)));
        $this->post($this->url())->assertForbidden();

        // The route gate passes with download alone; the service still wants backups.view and records the refusal.
        $this->asOperator([Permission::BackupsDownload]);
        $this->post($this->url())->assertRedirect(route('operator.websites.show', $this->website).'#backups')
            ->assertSessionHas('operator_error', fn (array $flash) => $flash['code'] === 'NOT_AUTHORIZED');
        $this->assertSame(['NOT_AUTHORIZED', 'NOT_AUTHORIZED'], $this->events('refused')->pluck('data.code')->all(), 'one at the route gate, one in the service');
        $this->assertCount(0, $this->events('granted'));
    }

    public function test_the_standard_operator_set_does_not_include_download(): void
    {
        $this->asOperator(Permission::standard());
        $this->get(route('operator.websites.show', $this->website))->assertOk()->assertDontSee($this->url(), false);
        $this->post($this->url())->assertForbidden();
    }

    public function test_customers_anonymous_visitors_and_other_roles_cannot_reach_it(): void
    {
        $customer = $this->website->customer->user;

        $this->post($this->url())->assertRedirect(route('operator.login'));
        $this->actingAs($customer)->post($this->url())->assertRedirect(route('operator.login'));
        $this->actingAs($customer, 'operator');
        $this->assertContains($this->post($this->url())->getStatusCode(), [302, 403, 404]);
        $owner = User::factory()->owner()->create();
        $this->actingAs($owner, 'operator');
        $this->assertContains($this->post($this->url())->getStatusCode(), [302, 403, 404]);

        $this->assertSame(0, AdminAuditEvent::where('event', 'operator.backup_download_granted')->count());
    }

    public function test_the_customer_area_never_mentions_or_exposes_it(): void
    {
        $customer = $this->website->customer->user;
        $this->supportOperator();
        $this->post($this->url())->assertOk()->streamedContent();

        $this->app['auth']->shouldUse('web');
        $page = $this->actingAs($customer)->get(route('account.websites.backups.index', $this->website))->assertOk();
        $html = strtolower($page->getContent());
        foreach (['support download', 'internal support', 'x-backup-object-sha256', 'operator', '/download/'] as $needle) {
            $this->assertStringNotContainsString($needle, $html, $needle);
        }
        foreach (Router::getRoutes()->getRoutes() as $route) {
            $this->assertFalse(str_starts_with($route->uri(), 'account') && str_contains($route->uri(), 'operator'), $route->uri());
        }
    }

    public function test_another_customers_website_and_backup_cannot_be_reached(): void
    {
        $this->supportOperator();
        $otherSite = $this->consoleSite('https://other-customer.example')['website'];
        $otherBackup = $this->verifiedBackup($otherSite);

        // A backup of another website under this website's URL (scope bindings) and the reverse.
        $this->post($this->url($this->website, $otherBackup))->assertNotFound();
        $this->post($this->url($otherSite, $this->backup))->assertNotFound();
        // Names that are not manifest objects, and traversal attempts, never reach the service.
        foreach (['../files', '..%2Ffiles', 'files.tar.gz', 'secrets', 'FILES', 'files/../../x'] as $object) {
            Cache::flush();
            $this->post('/operator/websites/'.$this->website->uuid.'/backups/'.$this->backup->uuid.'/download/'.$object)->assertNotFound();
        }
        $this->assertSame(0, AdminAuditEvent::where('event', 'operator.backup_download_granted')->count());

        // The legitimate download of the other site's own backup still streams only its own bytes.
        Cache::flush();
        $this->assertSame('FILES-'.$otherBackup->uuid, $this->streamed($otherSite, $otherBackup));
    }

    private function streamed(Website $website, Backup $backup, string $object = 'files'): string
    {
        Cache::flush();

        return $this->post($this->url($website, $backup, $object))->assertOk()->streamedContent();
    }

    public function test_only_verified_unexpired_undeleted_backups_can_be_downloaded(): void
    {
        $this->supportOperator();
        $cases = [
            'failed' => fn (Backup $b) => $b->forceFill(['status' => BackupStatus::Failed])->save(),
            'expired status' => fn (Backup $b) => $b->forceFill(['status' => BackupStatus::Expired])->save(),
            'deleted status' => fn (Backup $b) => $b->forceFill(['status' => BackupStatus::Deleted])->save(),
            'running' => fn (Backup $b) => $b->forceFill(['status' => BackupStatus::Running])->save(),
            'past expiry' => fn (Backup $b) => $b->forceFill(['expires_at' => now()->subMinute()])->save(),
            'objects deleted' => fn (Backup $b) => $b->forceFill(['objects_deleted_at' => now()])->save(),
        ];
        foreach ($cases as $label => $change) {
            $backup = $this->verifiedBackup($this->website);
            $change($backup);
            Cache::flush();

            $this->post($this->url(backup: $backup))->assertRedirect(route('operator.websites.show', $this->website).'#backups')
                ->assertSessionHas('operator_error', fn (array $flash) => $flash['code'] === 'BACKUP_NOT_DOWNLOADABLE' && str_contains($flash['message'], 'Only verified backups'));
        }
        $this->assertCount(count($cases), $this->events('refused'));
        $this->assertCount(0, $this->events('granted'));

        // A failed backup is not even offered on the page.
        $failed = Backup::where('status', BackupStatus::Failed)->sole();
        $this->get(route('operator.websites.show', $this->website))->assertOk()->assertDontSee($this->url(backup: $failed), false);
    }

    public function test_an_unverified_or_deleted_object_is_refused_and_a_type_without_the_object_too(): void
    {
        $this->supportOperator();
        $this->backup->objects()->where('name', 'database')->update(['status' => BackupObject::PENDING]);
        $this->post($this->url(object: 'database'))->assertSessionHas('operator_error', fn (array $f) => $f['code'] === 'OBJECT_NOT_DOWNLOADABLE');

        Cache::flush();
        $files = $this->verifiedBackup($this->website, BackupType::Files);
        $this->post($this->url(backup: $files, object: 'database'))->assertSessionHas('operator_error', fn (array $f) => $f['code'] === 'OBJECT_NOT_DOWNLOADABLE');

        Cache::flush();
        $this->backup->objectDeletions()->create(['object_name' => 'files', 'provider' => 'local', 'object_key' => $this->backup->objectKey(BackupObjectName::Files), 'state' => 'pending']);
        $this->post($this->url())->assertSessionHas('operator_error', fn (array $f) => $f['code'] === 'OBJECT_NOT_DOWNLOADABLE');
        $this->assertCount(3, $this->events('refused'));
    }

    public function test_the_kill_switch_stops_everything_and_hides_the_buttons(): void
    {
        $this->supportOperator();
        config(['backup.operator_downloads.enabled' => false]);

        $this->get(route('operator.websites.show', $this->website))->assertOk()->assertDontSee($this->url(), false);
        $this->post($this->url())->assertSessionHas('operator_error', fn (array $f) => $f['code'] === 'DOWNLOAD_DISABLED');
        $this->assertSame('DOWNLOAD_DISABLED', $this->events('refused')->sole()->data['code']);
    }

    public function test_the_website_page_shows_a_clearly_internal_download_section_in_english(): void
    {
        $this->supportOperator();
        app()->setLocale('hu');

        $this->get(route('operator.websites.show', $this->website))->assertOk()
            ->assertSee('Internal support download')
            ->assertSee('Customers do not see this.')
            ->assertSee('action="'.$this->url().'"', false)
            ->assertSee('action="'.$this->url(object: 'database').'"', false)
            ->assertSee('action="'.$this->url(object: 'manifest').'"', false);
    }

    public function test_downloads_are_rate_limited_per_operator(): void
    {
        $this->supportOperator();
        $this->post($this->url())->assertOk()->streamedContent();
        $this->post($this->url())->assertOk()->streamedContent();
        $this->post($this->url())->assertStatus(429);
    }

    public function test_losing_the_permission_mid_download_stops_the_next_block(): void
    {
        $operator = $this->supportOperator();
        $content = str_repeat('A', 4 * self::MIB);
        $this->storeObject($this->backup, 'files', $content);
        $output = new class extends DownloadResponseOutput
        {
            public int $flushes = 0;

            public ?\Closure $afterFlush = null;

            public function write(string $chunk): int
            {
                echo $chunk;

                return strlen($chunk);
            }

            public function flushAndCheckAbort(): bool
            {
                $this->flushes++;
                if ($this->afterFlush !== null) {
                    ($this->afterFlush)($this->flushes);
                }

                return false;
            }
        };
        // The second block is being written (flush 5-8): the owner takes the permission away.
        $output->afterFlush = fn (int $n) => $n === 5 ? $operator->forceFill(['operator_permissions' => [Permission::BackupsView->value]])->save() : null;
        $this->app->instance(DownloadResponseOutput::class, $output);

        $received = $this->post($this->url())->assertOk()->streamedContent();

        $this->assertLessThan(strlen($content), strlen($received));
        $this->assertSame(2 * self::MIB, strlen($received), 'the in-flight block finishes, the next one is never read');
        $this->assertSame('NOT_AUTHORIZED', $this->events('interrupted')->sole()->data['code']);
    }

    public function test_a_disconnecting_client_is_recorded_as_interrupted(): void
    {
        $this->supportOperator();
        $output = new class extends DownloadResponseOutput
        {
            public function write(string $chunk): int
            {
                echo $chunk;

                return strlen($chunk);
            }

            public function flushAndCheckAbort(): bool
            {
                return true;
            }
        };
        $this->app->instance(DownloadResponseOutput::class, $output);

        $this->post($this->url())->assertOk()->streamedContent();

        $this->assertSame('CLIENT_DISCONNECTED', $this->events('interrupted')->sole()->data['code']);
        $this->assertCount(0, $this->events('completed'));
    }

    public function test_s3_sse_c_objects_are_read_through_the_storage_layer_and_no_secret_leaks(): void
    {
        $rawKey = str_repeat("\x07", 32);
        $hexKey = bin2hex($rawKey);
        config(['backup.providers.s3' => ['driver' => 's3', 'bucket' => 'caregrid', 'key' => 'access-key-id-fixture', 'secret' => 'secret-access-fixture', 'region' => 'eu-central-1', 'endpoint' => 'https://s3.example', 'use_path_style_endpoint' => true, 'encryption_mode' => 'sse-c', 'sse_customer_key' => $hexKey, 'prefix' => 'customer-backups']]);
        $content = 'S3-DECRYPTED-ARCHIVE-BYTES';
        $this->backup->forceFill(['storage_provider' => 's3'])->save();
        $this->storeObject($this->backup, 'files', $content);

        $mock = new MockHandler;
        $sent = [];
        $mock->append(function (CommandInterface $command) use (&$sent, $content) {
            $sent[] = $command->toArray();

            return new Result(['Body' => Utils::streamFor($content)]);
        });
        $s3 = new S3Storage(config('backup.providers.s3'));
        (new \ReflectionProperty(S3Storage::class, 'client'))->setValue($s3, new S3Client(['version' => 'latest', 'region' => 'eu-central-1', 'credentials' => ['key' => 'k', 'secret' => 's'], 'handler' => $mock]));
        $manager = new StorageManager;
        $manager->set('s3', $s3);
        $this->app->instance(StorageManager::class, $manager);
        $this->supportOperator();
        $logged = [];
        Log::listen(function ($event) use (&$logged) {
            $logged[] = json_encode([$event->message, $event->context]);
        });

        $response = $this->post($this->url())->assertOk();
        $body = $response->streamedContent();

        $this->assertSame($content, $body);
        $this->assertCount(1, $sent);
        $this->assertSame('GetObject', $mock->getLastCommand()->getName());
        $this->assertSame(base64_encode($rawKey), $sent[0]['SSECustomerKey'], 'SSE-C is applied by the storage layer when reading');
        $this->assertSame('customer-backups/'.$this->backup->objectKey(BackupObjectName::Files), $sent[0]['Key']);

        $audit = json_encode(AdminAuditEvent::all()->map->toArray());
        $headers = json_encode($response->headers->all());
        foreach ([$hexKey, base64_encode($rawKey), 'access-key-id-fixture', 'secret-access-fixture', 's3.example', $this->backup->objectKey(BackupObjectName::Files), $this->website->uuid.'/'] as $secret) {
            $this->assertStringNotContainsString($secret, $audit, 'audit: '.$secret);
            $this->assertStringNotContainsString($secret, $headers, 'headers: '.$secret);
        }
        $this->assertNotEmpty($logged, 'the download is logged');
        foreach ($logged as $line) {
            foreach ([$hexKey, base64_encode($rawKey), 'secret-access-fixture', 'access-key-id-fixture', $this->backup->objectKey(BackupObjectName::Files)] as $secret) {
                $this->assertStringNotContainsString($secret, $line);
            }
        }
    }

    public function test_storage_errors_are_reported_as_a_fixed_code_without_provider_text(): void
    {
        $this->supportOperator();
        $failing = new class implements BackupStorage
        {
            public function name(): string
            {
                return 'local';
            }

            public function put(string $key, $stream, int $size, string $sha256): void {}

            public function verify(string $key, int $size, string $sha256): Verification
            {
                return Verification::passed(Verification::READBACK, $size);
            }

            public function readRange(string $key, int $offset, int $length): string
            {
                throw new \RuntimeException('private-fixture-secret https://signed.example/?X-Amz-Signature=abc');
            }

            public function delete(string $key): void {}
        };
        $manager = new StorageManager;
        $manager->set('local', $failing);
        $this->app->instance(StorageManager::class, $manager);

        $this->post($this->url())->assertOk()->streamedContent();

        $event = $this->events('interrupted')->sole();
        $this->assertSame('STORAGE_UNAVAILABLE', $event->data['code']);
        $this->assertStringNotContainsString('private-fixture-secret', json_encode($event->toArray()));
        $this->assertStringNotContainsString('X-Amz-Signature', json_encode($event->toArray()));
    }

    public function test_it_is_off_unless_switched_on_explicitly(): void
    {
        $config = require base_path('config/backup.php');
        $this->assertFalse($config['operator_downloads']['enabled'], 'default off, like customer downloads');
        $this->assertStringContainsString('BACKUP_OPERATOR_DOWNLOADS_ENABLED', file_get_contents(base_path('.env.example')));
    }

    /** @param  callable(): mixed  $call */
    private function refusalCode(callable $call): string
    {
        try {
            $call();
        } catch (BackupDownloadRefused $e) {
            return $e->errorCode;
        }

        return 'NOT_REFUSED';
    }

    public function test_the_service_checks_the_website_binding_itself(): void
    {
        $operator = $this->operator([Permission::BackupsView, Permission::BackupsDownload]);
        $otherSite = $this->consoleSite('https://other-customer.example')['website'];
        $service = app(OperatorBackupDownloads::class);

        $this->assertSame('BACKUP_NOT_FOUND', $this->refusalCode(fn () => $service->authorize($operator, $otherSite, $this->backup, 'files')));
        $this->assertSame('NOT_REFUSED', $this->refusalCode(fn () => $service->authorize($operator, $this->website, $this->backup, 'files')));
    }

    public function test_the_service_requires_an_active_operator(): void
    {
        $service = app(OperatorBackupDownloads::class);
        $unverified = User::factory()->operator([Permission::BackupsView, Permission::BackupsDownload])->unverified()->create();
        $this->assertTrue($unverified->hasOperatorPermission(Permission::BackupsDownload), 'the permission alone would pass');
        $this->assertSame('NOT_AUTHORIZED', $this->refusalCode(fn () => $service->authorize($unverified, $this->website, $this->backup, 'files')));

        $disabled = User::factory()->operator([Permission::BackupsView, Permission::BackupsDownload])->create(['operator_disabled_at' => now()]);
        $this->assertSame('NOT_AUTHORIZED', $this->refusalCode(fn () => $service->authorize($disabled, $this->website, $this->backup, 'files')));

        $customer = $this->website->customer->user;
        $this->assertSame('NOT_AUTHORIZED', $this->refusalCode(fn () => $service->authorize($customer, $this->website, $this->backup, 'files')));
    }

    public function test_an_object_whose_remote_size_differs_is_refused(): void
    {
        $this->supportOperator();
        $this->backup->objects()->where('name', 'files')->update(['remote_size' => 1]);

        $this->post($this->url())->assertSessionHas('operator_error', fn (array $f) => $f['code'] === 'OBJECT_NOT_DOWNLOADABLE');
    }

    public function test_the_last_block_is_only_released_after_a_final_recheck(): void
    {
        $operator = $this->supportOperator();
        $content = str_repeat('A', (int) (2.5 * self::MIB));
        $this->storeObject($this->backup, 'files', $content);
        $output = new class extends DownloadResponseOutput
        {
            public int $flushes = 0;

            public ?\Closure $afterFlush = null;

            public function write(string $chunk): int
            {
                echo $chunk;

                return strlen($chunk);
            }

            public function flushAndCheckAbort(): bool
            {
                $this->flushes++;
                if ($this->afterFlush !== null) {
                    ($this->afterFlush)($this->flushes);
                }

                return false;
            }
        };
        // Flush 8 ends the second block; every per-block check is behind us and only the final re-check is left.
        $output->afterFlush = fn (int $n) => $n === 8 ? $this->backup->forceFill(['status' => BackupStatus::Deleted])->save() : null;
        $this->app->instance(DownloadResponseOutput::class, $output);

        $received = $this->post($this->url())->assertOk()->streamedContent();

        $this->assertSame(2 * self::MIB, strlen($received), 'the last block was never released');
        $this->assertSame('BACKUP_NOT_DOWNLOADABLE', $this->events('interrupted')->sole()->data['code']);
    }

    public function test_one_download_per_operator_and_a_few_in_total_each_released_when_it_ends(): void
    {
        $first = $this->supportOperator();
        $service = app(OperatorBackupDownloads::class);

        // First request is authorized and holds its slot until its stream ends.
        $held = $service->authorize($first, $this->website, $this->backup, 'files');
        $this->assertCount(2, $held->locks);
        $this->post($this->url())->assertStatus(429)->assertHeader('Retry-After');
        $this->assertSame('DOWNLOAD_BUSY', $this->events('refused')->sole()->data['code']);
        $this->assertCount(1, $this->events('granted'), 'only the first was granted');

        // Ending the stream releases the slots.
        $output = new class extends DownloadResponseOutput
        {
            public function write(string $chunk): int
            {
                return strlen($chunk);
            }

            public function flushAndCheckAbort(): bool
            {
                return false;
            }
        };
        $service->stream($held, $output);
        $this->assertCount(1, $this->events('completed'));
        $this->assertTrue(Cache::lock('operator-backup-download:operator:'.$first->id, 5)->get(), 'the operator lock was released');
        Cache::lock('operator-backup-download:operator:'.$first->id)->forceRelease();

        // Global cap: two operators hold both slots, a third is turned away, and a finished download frees one.
        config(['backup.operator_downloads.max_concurrent' => 2]);
        $b = $this->operator([Permission::BackupsView, Permission::BackupsDownload]);
        $c = $this->operator([Permission::BackupsView, Permission::BackupsDownload]);
        $d = $this->operator([Permission::BackupsView, Permission::BackupsDownload]);
        $heldB = $service->authorize($b, $this->website, $this->backup, 'files');
        $heldC = $service->authorize($c, $this->website, $this->backup, 'files');
        $this->assertSame('DOWNLOAD_BUSY', $this->refusalCode(fn () => $service->authorize($d, $this->website, $this->backup, 'files')));
        $this->assertTrue(Cache::lock('operator-backup-download:operator:'.$d->id, 5)->get(), 'a refused request leaves no lock behind');
        Cache::lock('operator-backup-download:operator:'.$d->id)->forceRelease();

        $service->stream($heldB, $output);
        $this->assertSame('NOT_REFUSED', $this->refusalCode(fn () => $service->authorize($d, $this->website, $this->backup, 'files')));
        $service->stream($heldC, $output);
    }

    public function test_an_interrupted_stream_also_releases_its_slots(): void
    {
        $operator = $this->supportOperator();
        $this->storeObject($this->backup, 'files', str_repeat('A', 2 * self::MIB));
        $this->app->instance(DownloadResponseOutput::class, new class extends DownloadResponseOutput
        {
            public function write(string $chunk): int
            {
                echo $chunk;

                return strlen($chunk);
            }

            public function flushAndCheckAbort(): bool
            {
                return true;
            }
        });

        $this->post($this->url())->assertOk()->streamedContent();

        $this->assertCount(1, $this->events('interrupted'));
        $this->assertTrue(Cache::lock('operator-backup-download:operator:'.$operator->id, 5)->get());
    }

    public function test_exactly_one_end_row_is_written_per_download(): void
    {
        $this->supportOperator();
        $this->post($this->url())->assertOk()->streamedContent();

        $this->assertSame(1, $this->events('granted')->count());
        $this->assertSame(1, $this->events('completed')->count() + $this->events('interrupted')->count());
    }

    public function test_download_does_not_enable_restore_or_change_any_safety_switch(): void
    {
        $this->supportOperator();
        $this->post($this->url())->assertOk()->streamedContent();

        $this->assertFalse(config('backup.restore.enabled'));
        $this->assertSame(0, BackupRestore::count());
        $this->assertSame(0, File::exists($this->storageRoot.'-staging') ? count(File::allFiles($this->storageRoot.'-staging')) : 0, 'nothing is staged or written to disk');
    }
}

/** A local storage that records how it is read, to prove blocks stay bounded. */
final class RecordingLocalStorage implements BackupStorage
{
    public int $largestRead = 0;

    public int $reads = 0;

    private LocalStorage $inner;

    public function __construct(string $root)
    {
        $this->inner = new LocalStorage($root);
    }

    public function name(): string
    {
        return 'local';
    }

    public function put(string $key, $stream, int $size, string $sha256): void
    {
        $this->inner->put($key, $stream, $size, $sha256);
    }

    public function verify(string $key, int $size, string $sha256): Verification
    {
        return $this->inner->verify($key, $size, $sha256);
    }

    public function readRange(string $key, int $offset, int $length): string
    {
        $this->reads++;
        $this->largestRead = max($this->largestRead, $length);

        return $this->inner->readRange($key, $offset, $length);
    }

    public function delete(string $key): void
    {
        $this->inner->delete($key);
    }
}
