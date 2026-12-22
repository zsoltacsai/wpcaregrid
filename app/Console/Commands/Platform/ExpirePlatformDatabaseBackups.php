<?php

namespace App\Console\Commands\Platform;

use App\Platform\DisasterRecovery\PlatformBackupExpiry;
use Illuminate\Console\Command;

final class ExpirePlatformDatabaseBackups extends Command
{
    protected $signature = 'platform:database-backup-expire {--dry-run : List what is due, delete nothing} {--limit=50 : Most copies per run}';

    protected $description = 'Delete platform database backups after their expiry date; the three newest verified copies always stay.';

    public function handle(PlatformBackupExpiry $expiry): int
    {
        if ($this->option('dry-run')) {
            $due = $expiry->due()->orderBy('created_for_backup_at')->get(['uuid', 'retention_class', 'status', 'created_for_backup_at']);
            foreach ($due as $backup) {
                $this->line("{$backup->uuid} {$backup->retention_class} {$backup->status} {$backup->created_for_backup_at->toDateString()}");
            }
            $this->info($due->count().' due');
            if ($due->isNotEmpty() && ! $expiry->freshCopyStored()) {
                $this->warn('A real run would delete nothing: there is no fresh verified copy in the storage.');
            }
            if (($foreign = $expiry->foreign()) > 0) {
                $this->warn("{$foreign} copies belong to another environment and are never deleted from here.");
            }

            return self::SUCCESS;
        }
        if (! $expiry->enabled()) {
            $this->info('Off: nothing was deleted (PLATFORM_DB_BACKUP_EXPIRY_DELETION_ENABLED, platform recovery mode).');

            return self::SUCCESS;
        }

        $result = $expiry->apply(max(1, min(1000, (int) $this->option('limit'))));
        if ($result['blocked']) {
            $this->error('Nothing was deleted: there is no fresh verified copy in the storage.');

            return self::FAILURE;
        }
        $this->info("{$result['deleted']} deleted, {$result['failed']} failed");

        return $result['failed'] === 0 ? self::SUCCESS : self::FAILURE;
    }
}
