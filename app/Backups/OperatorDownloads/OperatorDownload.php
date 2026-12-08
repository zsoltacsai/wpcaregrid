<?php

namespace App\Backups\OperatorDownloads;

use App\Backups\BackupObjectName;

/**
 * One authorized operator download: what the response headers need, and the ids
 * the stream re-checks on every block. It deliberately holds no storage key,
 * provider setting or signed URL; the key is derived again from the stored
 * backup row when the bytes are read.
 */
final readonly class OperatorDownload
{
    public function __construct(
        public int $operatorId,
        public int $websiteId,
        public int $backupId,
        public int $objectId,
        public BackupObjectName $name,
        public int $size,
        public string $sha256,
        public string $filename,
        /** @var array<string, string> concurrency lock name => owner token, released when the stream ends */
        public array $locks = [],
    ) {}
}
