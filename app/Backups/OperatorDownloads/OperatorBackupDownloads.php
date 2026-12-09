<?php

namespace App\Backups\OperatorDownloads;

use App\Backups\BackupObjectName;
use App\Backups\BackupStatus;
use App\Backups\CustomerDownloads\BackupDownloadRefused;
use App\Backups\CustomerDownloads\DownloadResponseOutput;
use App\Backups\Storage\ObjectKey;
use App\Backups\Storage\StorageManager;
use App\Models\Backup;
use App\Models\BackupObject;
use App\Models\User;
use App\Models\Website;
use App\Operator\Permission;
use App\Owner\AdminAudit;
use App\Release\ProductionOperatorConsole;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\Log;
use Throwable;

/**
 * Internal support download of one stored backup object for an operator
 * (docs/BACKUP_ENGINE.md, "Operator support download"). Customers have no part
 * in this: no route, view, text, mail or audit row of theirs refers to it.
 *
 * What it guarantees, on authorization and again before every block is read:
 *  - the operator is active and holds both backups.view and backups.download,
 *  - the backup belongs to the website, is verified, not expired, not deleted,
 *  - the object is one of the backup's own manifest objects (files, database or
 *    manifest.json: a fixed name, never a path or key from the request), is
 *    verified and has no deletion on record,
 *  - the storage key is derived from the stored rows ({website_uuid}/{backup_uuid}/{file}).
 *
 * The bytes are read from storage in bounded blocks (BackupStorage::readRange,
 * which is where SSE-C is applied and removed for S3) and hashed while they go.
 * The final block is held back until the SHA-256 of everything read equals the
 * verified checksum, so a changed object ends as a short, visibly incomplete
 * download instead of a complete-looking wrong one. Nothing here is written to
 * disk, and no storage credential, SSE-C key, key or signed URL is returned,
 * logged or audited. Every attempt is an owner audit row (AdminAudit) holding
 * ids, the object kind, a refusal code and byte counts only.
 */
final class OperatorBackupDownloads
{
    /** Bytes handed to the response per write, so a slow client back-pressures early. */
    private const OUTPUT_CHUNK = 256 * 1024;

    public function __construct(private readonly StorageManager $storages) {}

    /** Off unless BACKUP_OPERATOR_DOWNLOADS_ENABLED is set: like customer downloads, an explicit rollout. */
    public function enabled(): bool
    {
        return (bool) config('backup.operator_downloads.enabled', false);
    }

    /**
     * Decide, audit and describe one download. Nothing is read from storage yet.
     *
     * @throws BackupDownloadRefused with a fixed, non-sensitive code
     */
    public function authorize(User $operator, Website $website, Backup $backup, string $object): OperatorDownload
    {
        $locks = [];
        try {
            [$current, $backupObject, $name] = $this->resolve($operator->id, $website->id, $backup->id, $object);
            if ($this->storages->isConfigured((string) $current->storage_provider) === false) {
                throw new BackupDownloadRefused('STORAGE_NOT_CONFIGURED');
            }
            $locks = $this->acquireSlots($operator->id);
        } catch (BackupDownloadRefused $e) {
            $this->audit('refused', $operator->id, $website->id, $backup, BackupObjectName::tryFrom($object)?->value, $e->errorCode);

            throw $e;
        }

        $this->audit('granted', $operator->id, $website->id, $backup, $name->value, null, null, (int) $backupObject->size);

        return new OperatorDownload(
            operatorId: $operator->id,
            websiteId: $website->id,
            backupId: $backup->id,
            objectId: $backupObject->id,
            name: $name,
            size: (int) $backupObject->size,
            sha256: strtolower((string) $backupObject->sha256),
            filename: 'backup-'.$backup->uuid.'-'.$name->filename(),
            locks: $locks,
        );
    }

    /**
     * A request the route gate (can:operator.backups.download) turned away never reaches authorize(); this records it.
     * Called from a Gate::after hook, only while that route is being handled. Ids and a fixed code only.
     */
    public function auditGateRefusal(User $operator): void
    {
        $route = request()->route();
        $website = $route?->parameter('website');
        $backup = $route?->parameter('backup');
        $uuid = is_object($backup) ? (string) $backup->uuid : (string) $backup;

        AdminAudit::record($operator, 'operator.backup_download_refused', 'backup', preg_match('/\A[0-9a-f-]{36}\z/i', $uuid) === 1 ? $uuid : 'unknown', array_filter([
            'operator' => $operator->id,
            'website' => is_object($website) ? $website->id : null,
            'backup' => is_object($backup) ? $backup->id : null,
            'object' => BackupObjectName::tryFrom((string) $route?->parameter('object'))?->value ?? 'unknown',
            'code' => 'NOT_AUTHORIZED',
        ], static fn ($value) => $value !== null));
    }

    /** Write the object to the response, block by block. Always records how it ended. */
    public function stream(OperatorDownload $download, DownloadResponseOutput $output): void
    {
        $submitted = 0;
        $failure = null;
        $completed = false;
        $recorded = false;
        $previousIgnoreUserAbort = ignore_user_abort(true);

        // A fatal error (the pool's max_execution_time cannot be lifted from here, a killed worker, a reload) skips
        // `finally`; shutdown functions still run, so the audit trail does not end at "granted".
        register_shutdown_function(function () use ($download, &$recorded, &$submitted): void {
            if ($recorded === false) {
                $recorded = true;
                $this->release($download);
                try {
                    $this->recordEnd($download, false, 'PROCESS_ENDED', $submitted);
                } catch (Throwable) {
                    // Nothing left to do at shutdown; the log line of the grant remains.
                }
            }
        });

        try {
            if (function_exists('set_time_limit') && @set_time_limit(0) === false) {
                // The limit stays as configured; the shutdown audit above covers a run that hits it.
                Log::notice('Operator backup download runs under the configured PHP time limit.');
            }
            $failure = $this->copy($download, $output, $submitted);
            $completed = $failure === null && $submitted === $download->size;
            $failure ??= $completed ? null : 'STREAM_INCOMPLETE';
        } catch (BackupDownloadRefused $e) {
            $failure = $e->errorCode;
        } catch (Throwable) {
            // Provider messages can carry endpoints or keys: only a fixed code survives.
            $failure = 'STORAGE_UNAVAILABLE';
        } finally {
            try {
                if ($recorded === false) {
                    $recorded = true;
                    $this->release($download);
                    $this->recordEnd($download, $completed, $failure, $submitted);
                }
            } finally {
                ignore_user_abort($previousIgnoreUserAbort);
            }
        }
    }

    /**
     * One download per operator and a small number in total: each stream holds a PHP-FPM worker for its whole
     * transfer, and the production pool is small. The slots are cache locks with a TTL safety release; they are
     * released when the stream ends.
     *
     * @return array<string, string> lock name => owner token
     *
     * @throws BackupDownloadRefused DOWNLOAD_BUSY
     */
    private function acquireSlots(int $operatorId): array
    {
        $ttl = max(60, (int) config('backup.operator_downloads.lock_seconds', 7200));
        $held = [];
        $candidates = ['operator-backup-download:operator:'.$operatorId];
        $slots = [];
        for ($i = 0, $max = max(1, (int) config('backup.operator_downloads.max_concurrent', 2)); $i < $max; $i++) {
            $slots[] = 'operator-backup-download:slot:'.$i;
        }

        $acquire = function (string $name) use ($ttl, &$held): bool {
            $lock = Cache::lock($name, $ttl);
            if ($lock->get()) {
                $held[$name] = $lock->owner();

                return true;
            }

            return false;
        };

        if ($acquire($candidates[0]) === false) {
            throw new BackupDownloadRefused('DOWNLOAD_BUSY');
        }
        foreach ($slots as $slot) {
            if ($acquire($slot)) {
                return $held;
            }
        }
        foreach ($held as $name => $owner) {
            Cache::restoreLock($name, $owner)->release();
        }

        throw new BackupDownloadRefused('DOWNLOAD_BUSY');
    }

    private function release(OperatorDownload $download): void
    {
        foreach ($download->locks as $name => $owner) {
            try {
                Cache::restoreLock($name, $owner)->release();
            } catch (Throwable) {
                // The TTL releases it.
            }
        }
    }

    /** @return string|null a failure code, or null when every byte was submitted */
    private function copy(OperatorDownload $download, DownloadResponseOutput $output, int &$submitted): ?string
    {
        $blockSize = max(1024 * 1024, min((int) config('backup.operator_downloads.block_size', 4 * 1024 * 1024), 8 * 1024 * 1024));
        $hash = hash_init('sha256');
        $pending = null;
        $offset = 0;

        while ($offset < $download->size) {
            [$backup, , $name] = $this->assertCurrent($download);
            $length = min($blockSize, $download->size - $offset);
            $bytes = $this->storages->provider((string) $backup->storage_provider)->readRange($backup->objectKey($name), $offset, $length);
            if (strlen($bytes) !== $length) {
                throw new BackupDownloadRefused('OBJECT_SIZE_MISMATCH');
            }
            hash_update($hash, $bytes);

            // The previous block is safe to release once the next one has been read in full.
            if ($pending !== null && ($failure = $this->emit($pending, $output, $submitted)) !== null) {
                return $failure;
            }
            $pending = $bytes;
            $offset += $length;
        }

        if (hash_equals($download->sha256, hash_final($hash)) === false) {
            throw new BackupDownloadRefused('OBJECT_INTEGRITY_MISMATCH');
        }
        $this->assertCurrent($download);

        return $pending === null ? 'STREAM_INCOMPLETE' : $this->emit($pending, $output, $submitted);
    }

    private function emit(string $block, DownloadResponseOutput $output, int &$submitted): ?string
    {
        foreach (str_split($block, self::OUTPUT_CHUNK) as $chunk) {
            $attempted = max(0, min(strlen($chunk), $output->write($chunk)));
            $submitted += $attempted;
            if ($output->flushAndCheckAbort()) {
                return 'CLIENT_DISCONNECTED';
            }
            if ($attempted !== strlen($chunk)) {
                return 'STREAM_INCOMPLETE';
            }
        }

        return null;
    }

    /**
     * Everything that may have changed since authorization, checked again from the database.
     *
     * @return array{0: Backup, 1: BackupObject, 2: BackupObjectName}
     */
    private function assertCurrent(OperatorDownload $download): array
    {
        $current = $this->resolve($download->operatorId, $download->websiteId, $download->backupId, $download->name->value);
        [, $object] = $current;
        if ($object->id !== $download->objectId || (int) $object->size !== $download->size || strtolower((string) $object->sha256) !== $download->sha256) {
            throw new BackupDownloadRefused('OBJECT_NOT_DOWNLOADABLE');
        }

        return $current;
    }

    /**
     * The one eligibility check: operator, website/backup binding, backup state, manifest object, storage key.
     *
     * @return array{0: Backup, 1: BackupObject, 2: BackupObjectName}
     *
     * @throws BackupDownloadRefused
     */
    private function resolve(int $operatorId, int $websiteId, int $backupId, string $object): array
    {
        if ($this->enabled() === false) {
            throw new BackupDownloadRefused('DOWNLOAD_DISABLED');
        }

        // Authoritative state on every call: a revoked permission or a disabled operator stops a running download.
        $operator = User::query()->find($operatorId);
        if ($operator === null || $operator->isActiveOperator() === false
            || $operator->hasOperatorPermission(Permission::BackupsView) === false
            || $operator->hasOperatorPermission(Permission::BackupsDownload) === false) {
            throw new BackupDownloadRefused('NOT_AUTHORIZED');
        }

        $website = Website::query()->find($websiteId);
        $backup = $website !== null ? Backup::query()->whereKey($backupId)->where('website_id', $websiteId)->first() : null;
        if ($backup === null) {
            throw new BackupDownloadRefused('BACKUP_NOT_FOUND');
        }

        // Production: the console's own gate is asked again on every block, but it reads config(), which this PHP process
        // loaded once: closing the console or unpinning an e-mail stops NEW downloads only. A running one ends at its next
        // block only through the database state read above (operator disabled, backups.download revoked).
        if (config('marketing_release.profile') === 'production_owner') {
            $console = app(ProductionOperatorConsole::class);
            if ($console->allowsUser($operator) === false || $console->allowsWebsiteAction($website, 'backup_download') === false) {
                throw new BackupDownloadRefused('NOT_AUTHORIZED');
            }
        }
        if ($backup->status !== BackupStatus::Verified || $backup->isRestorable() === false) {
            throw new BackupDownloadRefused('BACKUP_NOT_DOWNLOADABLE');
        }

        $name = BackupObjectName::tryFrom($object);
        if ($name === null || ($name !== BackupObjectName::Manifest && in_array($name->value, $backup->type->objects(), true) === false)) {
            throw new BackupDownloadRefused('OBJECT_NOT_DOWNLOADABLE');
        }

        $stored = $backup->objects()->where('name', $name->value)->first();
        if ($stored === null || $stored->status !== BackupObject::VERIFIED || $stored->verified_at === null || $stored->size < 1
            || $stored->size > (int) config('backup.upload.max_object_size', 50 * 1024 * 1024 * 1024)
            || is_string($stored->sha256) === false || preg_match('/\A[a-f0-9]{64}\z/i', $stored->sha256) !== 1
            || ($stored->remote_size !== null && $stored->remote_size !== $stored->size)
            || $backup->objectDeletions()->where('object_name', $name->value)->exists()) {
            throw new BackupDownloadRefused('OBJECT_NOT_DOWNLOADABLE');
        }

        try {
            ObjectKey::assert($backup->objectKey($name));
        } catch (Throwable) {
            throw new BackupDownloadRefused('OBJECT_NOT_DOWNLOADABLE');
        }

        return [$backup, $stored, $name];
    }

    private function recordEnd(OperatorDownload $download, bool $completed, ?string $failure, int $bytes): void
    {
        $backup = Backup::query()->find($download->backupId);
        if ($backup !== null) {
            $this->audit($completed ? 'completed' : 'interrupted', $download->operatorId, $download->websiteId, $backup, $download->name->value, $failure, $bytes, $download->size);
        }
    }

    private function audit(string $event, int $operatorId, int $websiteId, Backup $backup, ?string $kind, ?string $code = null, ?int $bytes = null, ?int $size = null): void
    {
        AdminAudit::record(User::query()->find($operatorId), 'operator.backup_download_'.$event, 'backup', (string) $backup->uuid, array_filter([
            'operator' => $operatorId,
            'website' => $websiteId,
            'backup' => $backup->id,
            'object' => $kind ?? 'unknown',
            'code' => $code,
            'bytes' => $bytes,
            'size' => $size,
        ], static fn ($value) => $value !== null));
    }
}
