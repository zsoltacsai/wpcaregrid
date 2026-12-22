<?php

namespace Tests\Feature\Platform;

use App\Connector\HealthStatus;
use App\Events\Platform\PlatformRecoverySignal;
use App\Models\PlatformDatabaseBackup;
use App\Owner\OwnerSettings;
use App\Owner\SystemStatus;
use App\Platform\DisasterRecovery\PlatformBackupExpiry;
use App\Platform\DisasterRecovery\PlatformDatabaseBackupService;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Event;
use Illuminate\Support\Facades\Storage;
use Illuminate\Support\Str;
use Tests\TestCase;

class PlatformBackupExpiryTest extends TestCase
{
    use RefreshDatabase;

    protected function setUp(): void
    {
        parent::setUp();
        $this->freezeSecond();
        config(['platform_backup.expiry_deletion.enabled' => true, 'platform_backup.disk' => 'platform_backups', 'platform_backup.storage_driver' => 'local',
            'platform.recovery_mode' => false]);
        Storage::fake('platform_backups');
        Event::fake([PlatformRecoverySignal::class]);
    }

    public function test_expired_copies_go_and_everything_else_stays(): void
    {
        $fresh = $this->backup(0);
        $this->backup(1);
        $young = $this->backup(6);
        $monthly = $this->backup(359, 360);
        $gone = [$this->backup(7), $this->backup(360, 3600), $this->backup(30, 7, 'failed'), $this->backup(30, 7, 'verification_failed'), $this->backup(30, 7, 'creating', false)];

        $this->artisan('platform:database-backup-expire --dry-run')->expectsOutputToContain('5 due')->assertSuccessful();
        $this->assertSame(0, PlatformDatabaseBackup::query()->where('status', 'deleted')->count(), 'A dry run deletes nothing.');

        $this->artisan('platform:database-backup-expire')->expectsOutputToContain('5 deleted, 0 failed')->assertSuccessful();

        foreach ($gone as $backup) {
            $this->assertSame('deleted', $backup->fresh()->status);
            $this->assertSame('deleted', $backup->deliveries()->sole()->retention_status);
            Storage::disk('platform_backups')->assertMissing([$backup->object_key, $backup->manifest_object_key]);
        }
        foreach ([$fresh, $young, $monthly] as $backup) {
            $this->assertSame('verified', $backup->fresh()->status);
            Storage::disk('platform_backups')->assertExists([$backup->object_key, $backup->manifest_object_key]);
        }
        Event::assertNotDispatched(PlatformRecoverySignal::class);
        $this->artisan('platform:database-backup-expire')->expectsOutputToContain('0 deleted, 0 failed')->assertSuccessful();
    }

    public function test_nothing_goes_without_a_fresh_verified_copy_in_the_storage(): void
    {
        $old = [$this->backup(41), $this->backup(40)];
        $kept = [$this->backup(20), $this->backup(19), $this->backup(18)];
        $this->assertSame(array_column($old, 'id'), app(PlatformBackupExpiry::class)->due()->pluck('id')->all(), 'The three newest verified copies are never due.');
        $this->refused();
        $this->artisan('platform:database-backup-expire --dry-run')->expectsOutputToContain('A real run would delete nothing')->assertSuccessful();

        $this->backup(0, 7, 'stored');
        $this->refused();

        $fresh = $this->backup(0);
        Storage::disk('platform_backups')->put($fresh->object_key, 'cut');
        $this->refused();
        Storage::disk('platform_backups')->delete($fresh->object_key);
        $this->refused();

        Storage::disk('platform_backups')->put($fresh->object_key, 'encrypted');
        $this->artisan('platform:database-backup-expire')->assertSuccessful();
        $this->assertSame(['deleted', 'deleted', 'deleted', 'verified', 'verified'], array_map(fn ($backup) => $backup->fresh()->status, [...$old, ...$kept]));
    }

    public function test_a_wrong_clock_or_another_environment_deletes_nothing(): void
    {
        $this->recent();
        $old = $this->backup(30);
        $future = $this->backup(-300);
        $this->refused();
        $future->deliveries()->delete();
        $future->delete();

        $foreign = $this->backup(30);
        $foreign->forceFill(['source_environment' => 'production'])->save();
        $this->artisan('platform:database-backup-expire --dry-run')->expectsOutputToContain('1 copies belong to another environment')->assertSuccessful();
        $this->artisan('platform:database-backup-expire')->expectsOutputToContain('1 deleted, 0 failed')->assertSuccessful();
        $this->assertSame(['deleted', 'verified'], [$old->fresh()->status, $foreign->fresh()->status]);
        Storage::disk('platform_backups')->assertExists($foreign->object_key);

        PlatformDatabaseBackup::query()->where('status', 'verified')->update(['source_environment' => 'production']);
        $this->backup(30, 7, 'failed');
        $this->refused(1);
    }

    public function test_verifying_an_old_copy_again_does_not_make_its_data_fresh(): void
    {
        $older = $this->backup(40);
        $latest = $this->backup(8);
        $this->backup(9);
        $this->backup(10);
        $older->forceFill(['verified_at' => now()])->save();
        $this->assertSame([$older->id], app(PlatformBackupExpiry::class)->due()->pluck('id')->all());
        $this->refused();
        $latest->forceFill(['verified_at' => now()])->save();
        $this->refused();
    }

    public function test_a_long_stored_retention_keeps_the_other_settings_and_is_capped_at_twelve_months(): void
    {
        config(['platform_backup.encryption.current_key_id' => 'test-v1', 'platform_backup.encryption.keys' => ['test-v1' => base64_encode(str_repeat('k', 32))]]);
        $settings = app(OwnerSettings::class);
        $settings->updateGroup('backups', array_replace($settings->group('backups'), ['backups.primary.frequency' => 'weekly', 'backups.retention.weekly' => 104, 'backups.retention.monthly' => 120]), null);
        $this->assertSame('weekly', app(OwnerSettings::class)->group('backups')['backups.primary.frequency']);
        $database = tempnam(sys_get_temp_dir(), 'wpcg-expiry-');
        config(['platform_backup.source_connection' => 'expiry_source', 'database.connections.expiry_source' => ['driver' => 'sqlite', 'database' => $database, 'prefix' => '']]);
        try {
            foreach (['weekly', 'monthly'] as $class) {
                $backup = app(PlatformDatabaseBackupService::class)->createManual($class);
                $this->assertSame(360, (int) $backup->created_for_backup_at->diffInDays($backup->expires_at), $class);
            }
        } finally {
            unlink($database);
        }
    }

    public function test_a_copy_that_cannot_be_deleted_is_reported_and_tried_again(): void
    {
        $this->recent();
        $stuck = $this->backup(30);
        $stuck->forceFill(['storage_disk' => 'elsewhere'])->save();
        $other = $this->backup(20);

        $this->artisan('platform:database-backup-expire')->expectsOutputToContain('1 deleted, 1 failed')->assertFailed();

        $this->assertSame(['verified', 'deleted'], [$stuck->fresh()->status, $other->fresh()->status]);
        Event::assertDispatched(PlatformRecoverySignal::class, fn ($event) => $event->type === PlatformRecoverySignal::RETENTION_CLEANUP_FAILED && $event->context['backup_uuid'] === $stuck->uuid);
        $stuck->forceFill(['storage_disk' => 'platform_backups'])->save();
        $this->artisan('platform:database-backup-expire')->expectsOutputToContain('1 deleted, 0 failed')->assertSuccessful();
    }

    public function test_it_is_off_by_default_stops_in_recovery_mode_and_respects_the_limit(): void
    {
        $this->assertFalse((require base_path('config/platform_backup.php'))['expiry_deletion']['enabled']);
        foreach ([0, 1, 2, 20, 30, 40] as $days) {
            $this->backup($days);
        }
        foreach ([['platform_backup.expiry_deletion.enabled' => 'true'], ['platform_backup.expiry_deletion.enabled' => true, 'platform.recovery_mode' => true]] as $closed) {
            config($closed);
            $this->artisan('platform:database-backup-expire')->expectsOutputToContain('Off: nothing was deleted')->assertSuccessful();
            $this->assertSame(0, app(PlatformBackupExpiry::class)->apply(10)['deleted']);
        }
        config(['platform.recovery_mode' => false]);
        $this->artisan('platform:database-backup-expire --limit=2')->expectsOutputToContain('2 deleted')->assertSuccessful();
        $this->assertSame(4, PlatformDatabaseBackup::query()->where('status', 'verified')->count());
    }

    public function test_a_deleted_copy_is_not_an_anomaly_and_cannot_be_verified_again(): void
    {
        $old = $this->backup(30);
        $this->recent();
        $this->artisan('platform:database-backup-expire')->assertSuccessful();
        $this->assertSame('deleted', $old->fresh()->status);
        $this->assertFalse(app(PlatformDatabaseBackupService::class)->verify($old), 'Also with a row loaded before the deletion.');

        $this->artisan('platform:database-backup-reconcile')->doesntExpectOutputToContain($old->uuid);
        $this->artisan('platform:database-backup-verify '.$old->uuid)->expectsOutputToContain('was deleted')->assertFailed();
        $this->assertSame('deleted', $old->fresh()->status);

        Storage::disk('platform_backups')->put($old->object_key, 'x');
        $this->artisan('platform:database-backup-reconcile')->expectsOutputToContain('deleted_backup_artifact_retained')->assertFailed();
    }

    public function test_the_owner_sees_copies_that_should_be_gone(): void
    {
        $status = fn () => collect(app(SystemStatus::class)->checks())->firstWhere('key', 'platform_backup_expiry')->status;
        $this->recent();
        $this->backup(8);
        $this->assertSame(HealthStatus::Healthy, $status(), 'Due since yesterday: the next run takes it.');
        $this->backup(9);
        $this->assertSame(HealthStatus::Attention, $status());
        config(['platform_backup.expiry_deletion.enabled' => false]);
        $this->assertSame(HealthStatus::Healthy, $status(), 'Off is the default, not a fault.');
    }

    /** The three copies that always stay. */
    private function recent(): void
    {
        foreach ([0, 1, 2] as $days) {
            $this->backup($days);
        }
    }

    private function refused(int $deletedBefore = 0): void
    {
        $this->artisan('platform:database-backup-expire')->expectsOutputToContain('no fresh verified copy')->assertFailed();
        $this->assertSame($deletedBefore, PlatformDatabaseBackup::query()->where('status', 'deleted')->count());
    }

    private function backup(int $ageDays, int $keepDays = 7, string $status = 'verified', bool $stored = true): PlatformDatabaseBackup
    {
        $uuid = (string) Str::uuid();
        $created = now()->subDays($ageDays);
        $backup = PlatformDatabaseBackup::query()->forceCreate(['uuid' => $uuid, 'source_environment' => 'testing', 'database_identity_sha256' => str_repeat('a', 64),
            'database_driver' => 'sqlite', 'retention_class' => 'daily', 'status' => $status, 'verification_status' => $status === 'verified' ? 'verified' : 'pending',
            'storage_disk' => 'platform_backups', 'object_key' => "platform-database/{$uuid}.enc", 'manifest_object_key' => "platform-database/{$uuid}.enc.manifest.json",
            'size_bytes' => strlen('encrypted'), 'created_for_backup_at' => $created, 'verified_at' => $status === 'verified' ? $created : null,
            'expires_at' => $created->copy()->addDays($keepDays)]);
        $backup->deliveries()->create(['destination_key' => 'primary', 'destination_type' => 'local', 'storage_disk' => 'platform_backups',
            'object_key' => $backup->object_key, 'manifest_object_key' => $backup->manifest_object_key, 'upload_status' => 'uploaded']);
        if ($stored) {
            Storage::disk('platform_backups')->put($backup->object_key, 'encrypted');
            Storage::disk('platform_backups')->put($backup->manifest_object_key, '{}');
        }

        return $backup;
    }
}
