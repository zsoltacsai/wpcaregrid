<?php

namespace Tests\Feature\Backups;

use App\Backups\BackupObjectName;
use App\Backups\CustomerDownloads\BackupDownloadRefused;
use App\Backups\CustomerDownloads\DownloadResponseOutput;
use App\Backups\OperatorDownloads\OperatorBackupDownloads;
use App\Backups\Storage\BackupStorage;
use App\Backups\Storage\LocalStorage;
use App\Backups\Storage\StorageManager;
use App\Backups\Storage\StorageUnavailable;
use App\Backups\Storage\Verification;
use App\Models\AdminAuditEvent;
use App\Models\Backup;
use App\Models\User;
use App\Models\Website;
use App\Operator\Permission;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Cache;
use Tests\Concerns\OperatesConsole;
use Tests\TestCase;

/**
 * Large-object proof for the internal operator download (docs/OPERATOR_BACKUP_DOWNLOAD_ENABLEMENT.md, "Prerequisite A").
 *
 * Synthetic objects of incompressible random bytes (the same shape as an encrypted archive) are written to the local
 * backup storage in 1 MiB steps and downloaded through the real route, controller and service. The response body goes
 * to a hashing sink, never to a buffer, so what the test measures is the application's own memory, not the test's.
 *
 * Size: OPERATOR_DOWNLOAD_LARGE_MB (default 256). OPERATOR_DOWNLOAD_REPORT=1 prints the measured values to stderr.
 * Hard-cap variant: php -d memory_limit=96M -d opcache.enable_cli=1 vendor/bin/phpunit --filter OperatorBackupDownloadLargeObjectTest
 */
class OperatorBackupDownloadLargeObjectTest extends TestCase
{
    use OperatesConsole, RefreshDatabase;

    private const MIB = 1024 * 1024;

    private Website $website;

    private Backup $backup;

    protected function setUp(): void
    {
        parent::setUp();
        $this->setUpBackups(['manual' => true, 'restore' => true]);
        // The shipped default block size: this is the configuration that runs in production.
        config(['backup.operator_downloads.enabled' => true, 'backup.operator_downloads.block_size' => 4 * self::MIB, 'backup.restore.enabled' => false]);
        $this->website = $this->consoleSite()['website'];
        $this->backup = $this->verifiedBackup($this->website);
    }

    protected function tearDown(): void
    {
        $this->tearDownBackups();
        parent::tearDown();
    }

    private function largeMib(): int
    {
        return max(64, (int) (getenv('OPERATOR_DOWNLOAD_LARGE_MB') ?: 256));
    }

    /** Write $mib MiB of random bytes as the backup's files object and return its SHA-256. */
    private function storeSyntheticObject(int $mib): string
    {
        $path = $this->storageRoot.'/'.$this->backup->objectKey(BackupObjectName::Files);
        $handle = fopen($path, 'wb');
        $hash = hash_init('sha256');
        for ($i = 0; $i < $mib; $i++) {
            $chunk = random_bytes(self::MIB);
            hash_update($hash, $chunk);
            fwrite($handle, $chunk);
        }
        fclose($handle);
        $sha = hash_final($hash);
        $size = $mib * self::MIB;
        $this->backup->objects()->where('name', 'files')->update(['size' => $size, 'received_bytes' => $size, 'sha256' => $sha]);

        return $sha;
    }

    private function operator(?array $permissions = null): User
    {
        return User::factory()->operator($permissions ?? [Permission::WebsitesView, Permission::BackupsView, Permission::BackupsDownload])->create();
    }

    private function bindSink(HashingSink $sink): void
    {
        $this->app->instance(DownloadResponseOutput::class, $sink);
    }

    private function downloadUrl(): string
    {
        return route('operator.websites.backups.download', [$this->website, $this->backup, 'files']);
    }

    /** @return array{peak: int, seconds: float, cpu: float} peak memory above the starting point, wall and CPU time */
    private function measured(callable $run): array
    {
        gc_collect_cycles();
        $start = memory_get_usage();
        memory_reset_peak_usage();
        $usage = getrusage();
        $t0 = hrtime(true);
        $run();
        $seconds = (hrtime(true) - $t0) / 1e9;
        $end = getrusage();
        $cpu = ($end['ru_utime.tv_sec'] - $usage['ru_utime.tv_sec']) + ($end['ru_utime.tv_usec'] - $usage['ru_utime.tv_usec']) / 1e6
            + ($end['ru_stime.tv_sec'] - $usage['ru_stime.tv_sec']) + ($end['ru_stime.tv_usec'] - $usage['ru_stime.tv_usec']) / 1e6;

        return ['peak' => memory_get_peak_usage() - $start, 'seconds' => $seconds, 'cpu' => $cpu];
    }

    private function events(string $suffix)
    {
        return AdminAuditEvent::where('event', 'operator.backup_download_'.$suffix)->get();
    }

    /** True when no download lock (per operator or in total) is held any more. */
    private function allLocksFree(User $operator): bool
    {
        $names = ['operator-backup-download:operator:'.$operator->id];
        for ($i = 0; $i < (int) config('backup.operator_downloads.max_concurrent'); $i++) {
            $names[] = 'operator-backup-download:slot:'.$i;
        }
        foreach ($names as $name) {
            $lock = Cache::lock($name, 5);
            if ($lock->get() === false) {
                return false;
            }
            $lock->release();
        }

        return true;
    }

    public function test_memory_stays_flat_while_the_object_grows(): void
    {
        $large = $this->largeMib();
        $small = 16;

        // Warm up (autoload, route cache, query plans) so the measurements compare like with like.
        $this->storeSyntheticObject(4);
        $this->actingAs($this->operator(), 'operator');
        $this->bindSink(new HashingSink);
        $this->post($this->downloadUrl())->assertOk()->streamedContent();

        $results = [];
        foreach ([$small, $large] as $mib) {
            $sha = $this->storeSyntheticObject($mib);
            $this->actingAs($this->operator(), 'operator'); // a new operator: the per-operator throttle counts requests
            $sink = new HashingSink;
            $this->bindSink($sink);

            $results[$mib] = $this->measured(function () use ($mib): void {
                $response = $this->post($this->downloadUrl())->assertOk()->assertHeader('Content-Length', (string) ($mib * self::MIB));
                $this->assertSame('', $response->streamedContent(), 'the sink took every byte: nothing was buffered in the response');
            });

            $this->assertSame($mib * self::MIB, $sink->bytes);
            $this->assertSame($sha, $sink->sha256(), 'every byte arrived, in order, intact');
        }

        if (getenv('OPERATOR_DOWNLOAD_REPORT') === '1') {
            foreach ($results as $mib => $r) {
                fwrite(STDERR, sprintf("\n[operator-download] %d MiB: peak +%.1f MiB, %.2f s wall, %.2f s CPU (%.2f s CPU/GiB), %.0f MiB/s\n",
                    $mib, $r['peak'] / self::MIB, $r['seconds'], $r['cpu'], $r['cpu'] / ($mib / 1024), $mib / max(0.001, $r['seconds'])));
            }
        }

        // Two 4 MiB blocks plus their 256 KiB output pieces and the framework's own working set: a few tens of MiB at most.
        $this->assertLessThan(32 * self::MIB, $results[$large]['peak'], 'peak memory of the large download is bounded');
        // The decisive check: a 16 times larger object must not need more memory (allow allocator noise).
        $this->assertLessThan(4 * self::MIB, abs($results[$large]['peak'] - $results[$small]['peak']), 'peak memory does not grow with the object size');
        $this->assertCount(3, $this->events('completed'));
        $this->assertCount(0, $this->events('interrupted'));
    }

    public function test_client_disconnect_midway_records_it_and_frees_every_lock(): void
    {
        $this->storeSyntheticObject(96);
        $operator = $this->operator();
        $this->actingAs($operator, 'operator');
        $sink = new HashingSink(abortAfter: 40 * self::MIB);
        $this->bindSink($sink);

        $this->post($this->downloadUrl())->assertOk()->streamedContent();

        $this->assertLessThan(96 * self::MIB, $sink->bytes, 'the stream stopped reading and writing after the disconnect');
        $this->assertGreaterThanOrEqual(40 * self::MIB, $sink->bytes);
        $this->assertCount(1, $this->events('granted'));
        $this->assertCount(0, $this->events('completed'));
        $interrupted = $this->events('interrupted')->sole();
        $this->assertSame('CLIENT_DISCONNECTED', $interrupted->data['code']);
        $this->assertSame($sink->bytes, $interrupted->data['bytes']);
        $this->assertSame(96 * self::MIB, $interrupted->data['size']);
        $this->assertTrue($this->allLocksFree($operator), 'the per-operator lock and the global slot are released');

        // The same operator can start again at once (a retry after a dropped connection is a normal case).
        $retry = new HashingSink;
        $this->bindSink($retry);
        $this->post($this->downloadUrl())->assertOk()->streamedContent();
        $this->assertSame(96 * self::MIB, $retry->bytes);
        $this->assertCount(1, $this->events('completed'));
    }

    public function test_storage_failing_midway_ends_as_one_interrupted_row_and_frees_the_locks(): void
    {
        $this->storeSyntheticObject(64);
        $operator = $this->operator();
        $manager = new StorageManager;
        $manager->set('local', new FailingAfterStorage($this->storageRoot, failOnRead: 6));
        $this->app->instance(StorageManager::class, $manager);

        $sink = new HashingSink;
        $service = $this->app->make(OperatorBackupDownloads::class);
        $download = $service->authorize($operator, $this->website, $this->backup, 'files');
        $this->assertFalse($this->allLocksFree($operator), 'the locks are held while the download is authorized');

        $service->stream($download, $sink);

        $this->assertSame(4 * self::MIB * 4, $sink->bytes, 'blocks before the failing read were sent, the held-back one was not');
        $row = $this->events('interrupted')->sole();
        $this->assertSame('STORAGE_UNAVAILABLE', $row->data['code']);
        $this->assertStringNotContainsString('storage.invalid', json_encode($row->data), 'the provider message never reaches the audit row');
        $this->assertCount(0, $this->events('completed'));
        $this->assertTrue($this->allLocksFree($operator));
    }

    public function test_the_slots_cap_parallel_downloads_and_are_returned_when_streams_end(): void
    {
        $this->storeSyntheticObject(8);
        $service = $this->app->make(OperatorBackupDownloads::class);
        $operators = [$this->operator(), $this->operator(), $this->operator()];

        $first = $service->authorize($operators[0], $this->website, $this->backup, 'files');
        $second = $service->authorize($operators[1], $this->website, $this->backup, 'files');
        try {
            $service->authorize($operators[2], $this->website, $this->backup, 'files');
            $this->fail('A third parallel download must be refused: the pool is sized for at most two.');
        } catch (BackupDownloadRefused $e) {
            $this->assertSame('DOWNLOAD_BUSY', $e->errorCode);
        }

        $service->stream($first, new HashingSink);
        $third = $service->authorize($operators[2], $this->website, $this->backup, 'files');
        $service->stream($second, new HashingSink);
        $service->stream($third, new HashingSink);

        $this->assertCount(3, $this->events('completed'));
        foreach ($operators as $operator) {
            $this->assertTrue($this->allLocksFree($operator));
        }
    }
}

/** A response output that hashes and counts what it is given and can report a disconnect. Holds nothing. */
final class HashingSink extends DownloadResponseOutput
{
    public int $bytes = 0;

    private \HashContext $hash;

    private ?string $final = null;

    public function __construct(private readonly ?int $abortAfter = null)
    {
        $this->hash = hash_init('sha256');
    }

    public function write(string $chunk): int
    {
        hash_update($this->hash, $chunk);
        $this->bytes += strlen($chunk);

        return strlen($chunk);
    }

    public function flushAndCheckAbort(): bool
    {
        return $this->abortAfter !== null && $this->bytes >= $this->abortAfter;
    }

    public function sha256(): string
    {
        return $this->final ??= hash_final($this->hash);
    }
}

/** Local storage that fails on the n-th read, like a storage provider dropping a connection mid-object. */
final class FailingAfterStorage implements BackupStorage
{
    private int $reads = 0;

    private LocalStorage $inner;

    public function __construct(string $root, private readonly int $failOnRead)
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
        if (++$this->reads === $this->failOnRead) {
            throw new StorageUnavailable('simulated provider failure with endpoint https://storage.invalid');
        }

        return $this->inner->readRange($key, $offset, $length);
    }

    public function delete(string $key): void
    {
        $this->inner->delete($key);
    }
}
