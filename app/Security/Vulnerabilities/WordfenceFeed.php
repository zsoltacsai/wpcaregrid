<?php

namespace App\Security\Vulnerabilities;

use App\Security\PlainText;
use App\Security\Severity;
use Illuminate\Support\Facades\File;
use Throwable;

/** Streaming Wordfence Intelligence v3 Scanner Feed importer and index reader. */
final class WordfenceFeed implements VulnerabilitySource
{
    private ?array $manifest = null;

    private ?array $catalog = null;

    private ?string $validatedGeneration = null;

    private bool $invalidIndex = false;

    /** @var array<string, list<array<string, mixed>>> */
    private array $loadedGroups = [];

    public function __construct(private readonly string $indexPath) {}

    public static function fromConfig(): self
    {
        return new self(self::indexPathFor((string) config('security.vulnerabilities.feed_path')));
    }

    public static function indexPathFor(string $feedPath): string
    {
        return preg_replace('/\.json$/', '', $feedPath).'.index.json';
    }

    public static function dataRootFor(string $indexPath): string
    {
        return $indexPath.'.data';
    }

    public function name(): string
    {
        return 'wordfence';
    }

    public function unavailableReason(): string
    {
        $manifest = $this->readManifest();
        if ($manifest === null) {
            return 'VULNERABILITY_FEED_UNAVAILABLE';
        }
        if ((int) config('security.vulnerabilities.max_age_hours') > 0
            && $this->freshnessTimestamp($manifest) < now()->subHours((int) config('security.vulnerabilities.max_age_hours'))->getTimestamp()) {
            return 'VULNERABILITY_FEED_STALE';
        }

        return 'VULNERABILITY_FEED_INVALID';
    }

    public function available(): bool
    {
        $manifest = $this->readManifest();
        if ($this->invalidIndex || $manifest === null || $manifest['entries'] < 1) {
            return false;
        }
        $maxAge = (int) config('security.vulnerabilities.max_age_hours');
        if ($maxAge > 0 && $this->freshnessTimestamp($manifest) < now()->subHours($maxAge)->getTimestamp()) {
            return false;
        }

        return $this->validIndex();
    }

    /** Validate the active index even when stale, before attaching HTTP validators to it. */
    public function generationIdentity(): ?string
    {
        return $this->validIndex() ? $this->readManifest()['generation'] : null;
    }

    private function validIndex(): bool
    {
        $manifest = $this->readManifest();
        if ($this->invalidIndex || $manifest === null || $manifest['entries'] < 1) {
            return false;
        }
        if ($this->validatedGeneration === $manifest['generation']) {
            return true;
        }

        $generationPath = self::dataRootFor($this->indexPath).DIRECTORY_SEPARATOR.$manifest['generation'];
        if (is_link($generationPath) || ! is_dir($generationPath)) {
            return false;
        }
        $catalog = $this->readCatalog($generationPath, $manifest['groups']);
        if ($catalog === null) {
            return false;
        }

        $expected = ['core' => 0, 'plugin' => 0, 'theme' => 0];
        foreach ($catalog as $group) {
            [$type, $slug] = explode('/', $group, 2);
            $expected[$type]++;
            $groupFile = self::groupFilePath($generationPath, $type, $slug);
            if ($groupFile === null) {
                return false;
            }
            if (is_link($groupFile) || ! is_file($groupFile)) {
                return false;
            }
        }
        foreach ($expected as $type => $number) {
            $directory = $generationPath.DIRECTORY_SEPARATOR.$type;
            if (! is_dir($directory)) {
                if ($number > 0) {
                    return false;
                }

                continue;
            }
            if (is_link($directory)) {
                return false;
            }
            $actual = 0;
            foreach (new \FilesystemIterator($directory, \FilesystemIterator::SKIP_DOTS) as $item) {
                if ($item->isLink() || ! $item->isFile() || ! self::isGroupFilename($item->getFilename())) {
                    return false;
                }
                $actual++;
            }
            if ($actual !== $number) {
                return false;
            }
        }

        $this->validatedGeneration = $manifest['generation'];

        return true;
    }

    public static function httpMetadataPathFor(string $indexPath): string
    {
        return $indexPath.'.http.json';
    }

    /** Untrusted sidecar values may extend freshness only for this exact generation. */
    private function freshnessTimestamp(array $manifest): int
    {
        $metadata = self::readHttpMetadata($this->indexPath);
        $checked = $metadata['last_checked_at'] ?? null;
        if (($metadata['generation'] ?? null) !== $manifest['generation']
            || ! is_int($checked) || $checked < $manifest['created_at'] || $checked > now()->getTimestamp()) {
            return $manifest['created_at'];
        }

        return $checked;
    }

    public static function readHttpMetadata(string $indexPath): array
    {
        $path = self::httpMetadataPathFor($indexPath);
        $size = @filesize($path);
        if (is_link($path) || ! is_file($path) || $size === false || $size > 4096) {
            return [];
        }
        try {
            $metadata = json_decode((string) @file_get_contents($path), true, 8, JSON_THROW_ON_ERROR);
        } catch (\ErrorException|\JsonException) {
            return [];
        }
        if (! is_array($metadata) || ! is_int($metadata['last_attempt_at'] ?? null)
            || $metadata['last_attempt_at'] < 0 || $metadata['last_attempt_at'] > now()->getTimestamp()
            || (isset($metadata['generation']) && (! is_string($metadata['generation'])
                || ! preg_match('/^[a-f0-9]{32}$/D', $metadata['generation'])))
            || (isset($metadata['last_checked_at']) && (! is_int($metadata['last_checked_at'])
                || $metadata['last_checked_at'] > now()->getTimestamp()))
            || (array_key_exists('validators', $metadata) && ! is_array($metadata['validators']))) {
            return [];
        }
        $metadata['validators'] ??= [];
        foreach ($metadata['validators'] as $name => $value) {
            if (! in_array($name, ['If-None-Match', 'If-Modified-Since'], true)
                || ! is_string($value) || $value === '' || strlen($value) > 1024 || preg_match('/[\r\n]/', $value)) {
                return [];
            }
        }

        return $metadata;
    }

    public function affecting(string $type, string $slug, string $version): array
    {
        if (! $this->available() || $version === '' || ! in_array($type, ['core', 'plugin', 'theme'], true)) {
            return [];
        }
        $slug = $type === 'core' ? 'wordpress' : self::normalizeSoftwareSlug($slug);
        if (! self::isSafeSoftwareSlug($slug)) {
            return [];
        }

        $groupKey = $type.'/'.$slug;
        if (! array_key_exists($groupKey, $this->loadedGroups)) {
            $manifest = $this->readManifest();
            $generationPath = self::dataRootFor($this->indexPath).DIRECTORY_SEPARATOR.$manifest['generation'];
            $catalog = $this->readCatalog($generationPath, $manifest['groups']);
            if ($catalog === null) {
                $this->invalidIndex = true;

                return [];
            }
            if (! in_array($groupKey, $catalog, true)) {
                $this->loadedGroups[$groupKey] = [];

                return [];
            }
            $path = self::groupFilePath($generationPath, $type, $slug);
            $size = $path === null ? false : @filesize($path);
            if ($path === null || is_link($path) || ! is_file($path) || $size === false || $size > 8 * 1024 * 1024) {
                $this->invalidIndex = true;

                return [];
            }

            $entries = [];
            if (is_file($path) && ($handle = @fopen($path, 'rb')) !== false) {
                while (($line = fgets($handle, 65537)) !== false) {
                    if (strlen($line) > 65536) {
                        $this->invalidIndex = true;
                        $entries = [];
                        break;
                    }
                    try {
                        $entry = json_decode($line, true, 16, JSON_THROW_ON_ERROR);
                    } catch (\JsonException) {
                        $this->invalidIndex = true;
                        $entries = [];
                        break;
                    }
                    if (! is_array($entry) || ! isset($entry['id'], $entry['title'], $entry['ranges'], $entry['patched'])
                        || ! array_key_exists('cve', $entry) || ! array_key_exists('cvss', $entry)
                        || ! array_key_exists('rating', $entry) || ! array_key_exists('reference', $entry)
                        || ! is_array($entry['ranges']) || ! array_is_list($entry['ranges']) || $entry['ranges'] === []) {
                        $this->invalidIndex = true;
                        $entries = [];
                        break;
                    }
                    try {
                        foreach ($entry['ranges'] as $range) {
                            self::assertValidRange($range);
                        }
                    } catch (\UnexpectedValueException) {
                        $this->invalidIndex = true;
                        $entries = [];
                        break;
                    }
                    $entries[] = $entry;
                }
                fclose($handle);
            }
            $this->loadedGroups[$groupKey] = $entries;
        }

        $matches = [];
        foreach ($this->loadedGroups[$groupKey] as $entry) {
            foreach ($entry['ranges'] as $range) {
                if (self::inRange($version, $range)) {
                    $matches[] = new Vulnerability(
                        id: $entry['id'],
                        title: $entry['title'],
                        cve: null,
                        cvssScore: null,
                        severity: $entry['rating'] ? Severity::tryFrom(strtolower($entry['rating'])) : null,
                        patchedVersions: $entry['patched'],
                        affected: $range['label'],
                        reference: $entry['reference'],
                        copyrightNotice: $entry['copyright_notice'],
                        copyrightLicense: $entry['copyright_license'],
                        copyrightLicenseUrl: $entry['copyright_license_url'],
                        mitreNotice: $entry['mitre_notice'],
                        mitreLicense: $entry['mitre_license'],
                        mitreLicenseUrl: $entry['mitre_license_url'],
                    );

                    continue 2;
                }
            }
        }

        return $matches;
    }

    /** Stream a complete JSON feed into a private generation; publish only its manifest atomically. */
    public static function import(string $feedFile, string $indexPath, ?AtomicIndexPublisher $publisher = null, ?string $legacyFeedPath = null, ?int $startedAt = null): int
    {
        $maxBytes = min(160 * 1024 * 1024, max(1, (int) config('security.vulnerabilities.max_bytes', 160 * 1024 * 1024)));
        $size = @filesize($feedFile);
        if (! is_file($feedFile) || $size === false || $size < 2 || $size > $maxBytes) {
            throw new WordfenceSyncFailure('feed_size_limit', 'The vulnerability feed is empty, unavailable, or exceeds its size limit.');
        }

        $dataRoot = self::dataRootFor($indexPath);
        File::ensureDirectoryExists(dirname($indexPath));
        File::ensureDirectoryExists($dataRoot);
        $generation = bin2hex(random_bytes(16));
        $staging = $dataRoot.DIRECTORY_SEPARATOR.'.stage-'.$generation;
        if (! @mkdir($staging, 0700) || is_link($staging)) {
            throw new WordfenceSyncFailure('staging_filesystem_failure', 'The vulnerability index generation could not be prepared safely.');
        }

        $groups = [];
        $groupFileOwners = [];
        $groupBytes = [];
        $records = 0;
        $entries = 0;
        $indexBytes = 0;
        $maxIndexBytes = (int) config('security.vulnerabilities.max_index_bytes', 128 * 1024 * 1024);
        $startedAt ??= (int) floor(microtime(true) * 1000);

        try {
            foreach (WordfenceJsonRecords::fromFile($feedFile) as $key => $record) {
                if (++$records > 100_000) {
                    throw new WordfenceSyncFailure('feed_record_limit', 'The vulnerability feed exceeds the supported record count.');
                }
                self::validateRecord($key, $record);
                if ($record['informational']) {
                    continue;
                }
                $cvss = [];
                foreach ($record['software'] as $software) {
                    $entry = self::normalizeSoftware($software, $record, $key, $cvss);
                    $type = $entry['type'];
                    $slug = $entry['slug'];
                    unset($entry['type'], $entry['slug']);
                    $groupKey = $type.'/'.$slug;
                    if (! isset($groups[$groupKey])) {
                        if (count($groups) >= 50_000) {
                            throw new WordfenceSyncFailure('feed_group_limit', 'The vulnerability feed exceeds the supported software-group count.');
                        }
                        $filename = self::groupFilename($slug);
                        $fileKey = $type.'/'.$filename;
                        if (isset($groupFileOwners[$fileKey]) && $groupFileOwners[$fileKey] !== $groupKey) {
                            throw new WordfenceSyncFailure('feed_schema_invalid', 'The vulnerability feed contains colliding software identifiers.', subcode: 'software.slug_collision');
                        }
                        $path = $staging.DIRECTORY_SEPARATOR.$type.DIRECTORY_SEPARATOR.$filename;
                        File::ensureDirectoryExists(dirname($path));
                        $groups[$groupKey] = $path;
                        $groupFileOwners[$fileKey] = $groupKey;
                    }
                    $line = json_encode($entry, JSON_UNESCAPED_SLASHES | JSON_THROW_ON_ERROR)."\n";
                    $indexBytes += strlen($line);
                    $groupBytes[$groupKey] = ($groupBytes[$groupKey] ?? 0) + strlen($line);
                    if ($indexBytes > $maxIndexBytes || $groupBytes[$groupKey] > 8 * 1024 * 1024
                        || file_put_contents($groups[$groupKey], $line, FILE_APPEND | LOCK_EX) !== strlen($line)) {
                        throw new WordfenceSyncFailure('index_storage_failure', 'The vulnerability index exceeds its storage limit or could not be written.');
                    }
                    $entries++;
                }
            }
            if ($entries === 0) {
                throw new WordfenceSyncFailure('feed_empty_or_unsupported', 'The vulnerability feed contains no supported vulnerability records.');
            }

            $current = self::readManifestFile($indexPath);
            $currentStartedAt = $current['started_at'] ?? (isset($current['created_at']) ? $current['created_at'] * 1000 : null);
            if (is_int($currentStartedAt) && $currentStartedAt >= $startedAt) {
                throw new WordfenceSyncFailure('stale_generation', 'A newer synchronization generation is already active.');
            }
            if ($legacyFeedPath !== null && (file_exists($legacyFeedPath) || is_link($legacyFeedPath))) {
                if (is_link($legacyFeedPath) || ! is_file($legacyFeedPath) || ! @unlink($legacyFeedPath)) {
                    throw new WordfenceSyncFailure('index_publication_failure', 'The legacy raw feed cache could not be removed safely.');
                }
            }

            $catalog = json_encode(array_keys($groups), JSON_UNESCAPED_SLASHES | JSON_THROW_ON_ERROR);
            if (strlen($catalog) > 8 * 1024 * 1024 || file_put_contents($staging.DIRECTORY_SEPARATOR.'catalog.json', $catalog, LOCK_EX) !== strlen($catalog)) {
                throw new WordfenceSyncFailure('index_publication_failure', 'The vulnerability index catalog could not be written safely.');
            }
            $publishedGeneration = $dataRoot.DIRECTORY_SEPARATOR.$generation;
            try {
                app(WordfenceIndexAccess::class)->allowPhpReadOnGeneration($staging);
            } catch (Throwable $exception) {
                throw new WordfenceSyncFailure('index_publication_failure', 'The vulnerability index permissions could not be prepared safely.', $exception);
            }
            if (! @rename($staging, $publishedGeneration)) {
                throw new WordfenceSyncFailure('index_publication_failure', 'The vulnerability index generation could not be installed.');
            }

            $manifest = [
                'format' => 'wordfence-intelligence-v3-scanner',
                'source' => 'wordfence',
                'endpoint' => 'https://www.wordfence.com/api/intelligence/v3/vulnerabilities/scanner',
                'generation' => $generation,
                'started_at' => $startedAt,
                'created_at' => now()->getTimestamp(),
                'records' => $records,
                'entries' => $entries,
                'groups' => count($groups),
                'feed_bytes' => $size,
            ];
            $temporary = tempnam(dirname($indexPath), 'wpcg-index-');
            if ($temporary === false || realpath(dirname($temporary)) !== realpath(dirname($indexPath))) {
                throw new WordfenceSyncFailure('index_publication_failure', 'The vulnerability index manifest could not be prepared safely.');
            }
            try {
                $json = json_encode($manifest, JSON_UNESCAPED_SLASHES | JSON_THROW_ON_ERROR);
                if (file_put_contents($temporary, $json, LOCK_EX) !== strlen($json)) {
                    throw new WordfenceSyncFailure('index_publication_failure', 'The vulnerability index manifest could not be written.');
                }
                try {
                    ($publisher ?? new AtomicIndexPublisher(app(WordfenceIndexAccess::class)))->publish($temporary, $indexPath);
                } catch (Throwable $exception) {
                    throw new WordfenceSyncFailure('index_publication_failure', 'The validated vulnerability index could not be published.', $exception);
                }
            } finally {
                File::delete($temporary);
            }
            self::pruneOldGenerations($dataRoot, $generation);

            return $entries;
        } catch (\JsonException) {
            throw new WordfenceSyncFailure('feed_json_invalid', 'The vulnerability feed contains data that cannot be indexed safely.');
        } finally {
            if (is_dir($staging) && ! is_link($staging)) {
                File::deleteDirectory($staging);
            }
        }
    }

    private static function validateRecord(string $key, array $record): void
    {
        if (! preg_match('/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i', $key)
            || ! is_string($record['id'] ?? null) || strcasecmp($record['id'], $key) !== 0) {
            throw new WordfenceSyncFailure('feed_schema_invalid', 'The vulnerability feed record has an invalid identifier.', subcode: 'record.id_invalid');
        }
        if (! is_string($record['title'] ?? null) || trim($record['title']) === '') {
            throw new WordfenceSyncFailure('feed_schema_invalid', 'The vulnerability feed record has an invalid title.', subcode: 'record.title_invalid');
        }
        if (! is_array($record['software'] ?? null) || ! array_is_list($record['software']) || $record['software'] === []) {
            throw new WordfenceSyncFailure('feed_schema_invalid', 'The vulnerability feed record has invalid software metadata.', subcode: 'record.software_shape');
        }
        if (! is_bool($record['informational'] ?? null)) {
            throw new WordfenceSyncFailure('feed_schema_invalid', 'The vulnerability feed record has an invalid informational flag.', subcode: 'record.informational_type');
        }
        if (! is_array($record['references'] ?? null) || ! array_is_list($record['references'])) {
            throw new WordfenceSyncFailure('feed_schema_invalid', 'The vulnerability feed record has invalid references.', subcode: 'record.references_shape');
        }
        if (array_filter($record['references'], fn ($reference) => ! is_string($reference))) {
            throw new WordfenceSyncFailure('feed_schema_invalid', 'The vulnerability feed record has invalid references.', subcode: 'record.references_item_type');
        }
        if (! (is_null($record['published'] ?? null) || is_string($record['published']) && preg_match('/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/', $record['published']))) {
            throw new WordfenceSyncFailure('feed_schema_invalid', 'The vulnerability feed record has an invalid publication date.', subcode: 'record.published_type_or_format');
        }
        if (array_key_exists('copyrights', $record) && ! is_null($record['copyrights']) && ! $record['copyrights'] instanceof \stdClass) {
            throw new WordfenceSyncFailure('feed_schema_invalid', 'The vulnerability feed has invalid copyright metadata.', subcode: 'record.copyrights_object_or_null');
        }
    }

    private static function normalizeSoftware(mixed $software, array $record, string $id, array $cvss): array
    {
        if (! $software instanceof \stdClass) {
            throw new WordfenceSyncFailure('feed_schema_invalid', 'The vulnerability feed contains invalid software metadata.', subcode: 'software.object_required');
        }
        $software = get_object_vars($software);
        $type = $software['type'] ?? null;
        $slug = $software['slug'] ?? null;
        if (! is_string($type) || ! in_array($type, ['core', 'plugin', 'theme'], true) || ! is_string($slug)) {
            throw new WordfenceSyncFailure('feed_schema_invalid', 'The vulnerability feed contains unsupported software metadata.', subcode: 'software.type_or_slug');
        }
        if (! is_string($software['name'] ?? null)) {
            throw new WordfenceSyncFailure('feed_schema_invalid', 'The vulnerability feed contains invalid software metadata.', subcode: 'software.name_type');
        }
        $slug = self::normalizeSoftwareSlug($slug);
        if ($type === 'core') {
            if (! self::isSafeSoftwareSlug($slug, allowEmpty: true)) {
                throw new WordfenceSyncFailure('feed_schema_invalid', 'The vulnerability feed contains an invalid software slug.', subcode: 'software.slug_format');
            }
            // Wordfence uses slug as a provider-side software identifier. Keep accepting
            // safe provider identifiers, but map core records to our stable inventory key.
            $slug = 'wordpress';
        } elseif (! self::isSafeSoftwareSlug($slug)) {
            throw new WordfenceSyncFailure('feed_schema_invalid', 'The vulnerability feed contains an invalid software slug.', subcode: 'software.slug_format');
        }
        $versions = $software['affected_versions'] ?? null;
        if (! $versions instanceof \stdClass || get_object_vars($versions) === []) {
            throw new WordfenceSyncFailure('feed_schema_invalid', 'The vulnerability feed contains invalid affected-version metadata.', subcode: 'software.affected_versions_object');
        }
        if (! is_bool($software['patched'] ?? null)) {
            throw new WordfenceSyncFailure('feed_schema_invalid', 'The vulnerability feed contains an invalid patched flag.', subcode: 'software.patched_type');
        }
        if (! is_array($software['patched_versions'] ?? null) || ! array_is_list($software['patched_versions'])) {
            throw new WordfenceSyncFailure('feed_schema_invalid', 'The vulnerability feed contains invalid patched-version metadata.', subcode: 'software.patched_versions_list');
        }

        $ranges = [];
        foreach ($versions as $label => $range) {
            if (! $range instanceof \stdClass) {
                throw new WordfenceSyncFailure('feed_schema_invalid', 'The vulnerability feed contains an invalid affected-version range.', subcode: 'software.affected_version_range_object');
            }
            $range = get_object_vars($range);
            if (! is_string($range['from_version'] ?? null) || ! is_string($range['to_version'] ?? null)
                || ! is_bool($range['from_inclusive'] ?? null) || ! is_bool($range['to_inclusive'] ?? null)) {
                throw new WordfenceSyncFailure('feed_schema_invalid', 'The vulnerability feed contains an invalid affected-version range.', subcode: 'software.affected_version_range_fields');
            }
            foreach (['from_version', 'to_version'] as $key) {
                // Wordfence defines version bounds as strings and reserves only the standalone "*".
                // Plugin/theme versions may contain spaces, prefixes, suffixes, or prerelease text.
                if (! self::isSafeVersionToken($range[$key], allowWildcard: true)) {
                    throw new WordfenceSyncFailure('feed_schema_invalid', 'The vulnerability feed contains an unsupported software version.', subcode: 'software.version_token');
                }
            }
            $ranges[] = [
                'label' => substr((string) $label, 0, 128),
                'from' => $range['from_version'],
                'from_inclusive' => $range['from_inclusive'],
                'to' => $range['to_version'],
                'to_inclusive' => $range['to_inclusive'],
            ];
        }
        foreach ($software['patched_versions'] as $patched) {
            if (! self::isSafeVersionToken($patched, allowWildcard: false)) {
                throw new WordfenceSyncFailure('feed_schema_invalid', 'The vulnerability feed contains invalid patched-version metadata.', subcode: 'software.patched_version_token');
            }
        }

        $reference = null;
        foreach ($record['references'] as $candidate) {
            if (! is_string($candidate)) {
                continue;
            }
            $candidate = preg_replace('#^http://www\.wordfence\.com/#i', 'https://www.wordfence.com/', $candidate);
            $parts = parse_url($candidate);
            if (($parts['scheme'] ?? null) === 'https' && ($parts['host'] ?? null) === 'www.wordfence.com'
                && str_starts_with($parts['path'] ?? '', '/threat-intel/vulnerabilities/')) {
                $reference = $candidate;
                break;
            }
        }
        $copyrights = $record['copyrights'] ?? null;
        $copyrights = $copyrights instanceof \stdClass ? get_object_vars($copyrights) : [];
        if (array_key_exists('message', $copyrights) && ! is_string($copyrights['message'])) {
            throw new WordfenceSyncFailure('feed_schema_invalid', 'The vulnerability feed has invalid copyright metadata.', subcode: 'copyrights.message_type');
        }
        foreach (['defiant', 'mitre'] as $party) {
            if (array_key_exists($party, $copyrights) && $copyrights[$party] !== null && ! $copyrights[$party] instanceof \stdClass) {
                throw new WordfenceSyncFailure('feed_schema_invalid', 'The vulnerability feed has invalid copyright metadata.', subcode: 'copyrights.'.$party.'_object');
            }
        }
        $defiantPresent = ($copyrights['defiant'] ?? null) instanceof \stdClass;
        $mitrePresent = ($copyrights['mitre'] ?? null) instanceof \stdClass;
        $defiant = ($copyrights['defiant'] ?? null) instanceof \stdClass ? get_object_vars($copyrights['defiant']) : [];
        $mitre = ($copyrights['mitre'] ?? null) instanceof \stdClass ? get_object_vars($copyrights['mitre']) : [];
        if ($defiantPresent && (! is_string($defiant['notice'] ?? null) || ! is_string($defiant['license'] ?? null)
            || ! is_string($defiant['license_url'] ?? null) || $reference === null)) {
            throw new WordfenceSyncFailure('feed_schema_invalid', 'Wordfence copyright attribution is incomplete.', subcode: $reference === null ? 'copyrights.defiant_reference_missing' : 'copyrights.defiant_fields');
        }
        if ($mitrePresent && (! is_string($mitre['notice'] ?? null) || ! is_string($mitre['license'] ?? null)
            || ! is_string($mitre['license_url'] ?? null))) {
            throw new WordfenceSyncFailure('feed_schema_invalid', 'MITRE copyright attribution is incomplete.', subcode: 'copyrights.mitre_fields');
        }

        return [
            'type' => $type,
            'slug' => $slug,
            'id' => substr($id, 0, 48),
            'title' => PlainText::clean($record['title'], 191),
            'cve' => null,
            'cvss' => null,
            'rating' => null,
            'patched' => $software['patched_versions'],
            'ranges' => $ranges,
            'reference' => $reference,
            'copyright_notice' => $defiant['notice'] ?? null,
            'copyright_license' => $defiant['license'] ?? null,
            'copyright_license_url' => $defiant['license_url'] ?? null,
            'mitre_notice' => $mitre['notice'] ?? null,
            'mitre_license' => $mitre['license'] ?? null,
            'mitre_license_url' => $mitre['license_url'] ?? null,
        ];
    }

    public static function inRange(string $version, array $range): bool
    {
        self::assertValidRange($range);
        if (! self::isSafeVersionToken($version, allowWildcard: false)) {
            return false;
        }

        $from = $range['from'] === '*' ? null : $range['from'];
        $to = $range['to'] === '*' ? null : $range['to'];

        // WordPress compares plugin and theme versions with PHP's version_compare(). Keep
        // provider tokens unchanged so matching follows that behavior, including prereleases.
        return ($from === null || version_compare($version, $from, $range['from_inclusive'] ? '>=' : '>'))
            && ($to === null || version_compare($version, $to, $range['to_inclusive'] ? '<=' : '<'));
    }

    private static function assertValidRange(mixed $range): void
    {
        if (! is_array($range) || ! is_string($range['label'] ?? null)
            || ! is_string($range['from'] ?? null) || ! self::isSafeVersionToken($range['from'], allowWildcard: true)
            || ! is_string($range['to'] ?? null) || ! self::isSafeVersionToken($range['to'], allowWildcard: true)
            || ! is_bool($range['from_inclusive'] ?? null) || ! is_bool($range['to_inclusive'] ?? null)) {
            throw new \UnexpectedValueException('Malformed Wordfence version range.');
        }
    }

    public static function isSafeVersionToken(mixed $version, bool $allowWildcard): bool
    {
        if (! is_string($version) || $version === '' || strlen($version) > 128 || preg_match('//u', $version) !== 1
            || preg_match('/[\p{Cc}\p{Cf}]/u', $version) === 1) {
            return false;
        }

        if ($version === '*') {
            return $allowWildcard;
        }

        return trim($version) !== '';
    }

    /** Wordfence documents software slugs as identifiers, not as a fixed ASCII grammar. */
    public static function isSafeSoftwareSlug(mixed $slug, bool $allowEmpty = false): bool
    {
        if (! is_string($slug) || strlen($slug) > 128 || preg_match('//u', $slug) !== 1
            || preg_match('/[\p{Cc}\p{Cf}]/u', $slug) === 1) {
            return false;
        }

        if ($slug === '' && $allowEmpty) {
            return true;
        }

        return $slug !== '' && trim($slug) === $slug
            && preg_match('/^[\p{Z}]|[\p{Z}]$/u', $slug) !== 1;
    }

    public static function normalizeSoftwareSlug(string $slug): string
    {
        return strtolower($slug);
    }

    private static function groupFilePath(string $generationPath, string $type, string $slug): ?string
    {
        if (! in_array($type, ['core', 'plugin', 'theme'], true) || ! self::isSafeSoftwareSlug($slug)) {
            return null;
        }

        $directory = $generationPath.DIRECTORY_SEPARATOR.$type;
        $hashedPath = $directory.DIRECTORY_SEPARATOR.self::groupFilename($slug);
        if (file_exists($hashedPath) || is_link($hashedPath)) {
            return $hashedPath;
        }

        // Read generations from the previous direct-slug filename format.
        if (preg_match('/^[a-z0-9][a-z0-9_-]{0,99}$/', $slug)) {
            $legacyPath = $directory.DIRECTORY_SEPARATOR.$slug.'.jsonl';
            if (file_exists($legacyPath) || is_link($legacyPath)) {
                return $legacyPath;
            }
        }

        return $hashedPath;
    }

    private static function groupFilename(string $slug): string
    {
        $filename = preg_match('/^[a-z0-9][a-z0-9_-]{0,99}$/', $slug) ? $slug : 'wfi-'.hash('sha256', $slug);

        return $filename.'.jsonl';
    }

    private static function isGroupFilename(string $filename): bool
    {
        return preg_match('/^(?:wfi-[a-f0-9]{64}|[a-z0-9][a-z0-9_-]{0,99})\.jsonl$/', $filename) === 1;
    }

    private function readManifest(): ?array
    {
        if ($this->manifest !== null) {
            return $this->manifest;
        }

        return $this->manifest = self::readManifestFile($this->indexPath);
    }

    private static function readManifestFile(string $path): ?array
    {
        $size = @filesize($path);
        if (is_link($path) || ! is_file($path) || $size === false || $size > 4096) {
            return null;
        }
        try {
            $contents = @file_get_contents($path);
            if ($contents === false) {
                return null;
            }
            $manifest = json_decode($contents, true, 8, JSON_THROW_ON_ERROR);
        } catch (\ErrorException|\JsonException) {
            return null;
        }
        if (! is_array($manifest) || ($manifest['format'] ?? null) !== 'wordfence-intelligence-v3-scanner'
            || ($manifest['source'] ?? null) !== 'wordfence'
            || ($manifest['endpoint'] ?? null) !== 'https://www.wordfence.com/api/intelligence/v3/vulnerabilities/scanner'
            || ! preg_match('/^[a-f0-9]{32}$/', $manifest['generation'] ?? '')
            || ! is_int($manifest['created_at'] ?? null) || ! is_int($manifest['started_at'] ?? null)
            || ! is_int($manifest['entries'] ?? null) || ! is_int($manifest['records'] ?? null) || ! is_int($manifest['groups'] ?? null)) {
            return null;
        }

        return $manifest;
    }

    private function readCatalog(string $generationPath, int $expectedGroups): ?array
    {
        if ($this->catalog !== null) {
            return $this->catalog;
        }
        $path = $generationPath.DIRECTORY_SEPARATOR.'catalog.json';
        $size = @filesize($path);
        if (is_link($path) || ! is_file($path) || $size === false || $size < 2 || $size > 8 * 1024 * 1024) {
            return null;
        }
        try {
            $contents = @file_get_contents($path);
            if ($contents === false) {
                return null;
            }
            $catalog = json_decode($contents, true, 4, JSON_THROW_ON_ERROR);
        } catch (\ErrorException|\JsonException) {
            return null;
        }
        if (! is_array($catalog) || ! array_is_list($catalog) || count($catalog) !== $expectedGroups) {
            return null;
        }
        $seen = [];
        foreach ($catalog as $group) {
            if (! is_string($group) || isset($seen[$group])) {
                return null;
            }
            $parts = explode('/', $group, 2);
            if (count($parts) !== 2) {
                return null;
            }
            [$type, $slug] = $parts;
            if (! in_array($type, ['core', 'plugin', 'theme'], true)
                || ! self::isSafeSoftwareSlug($slug, allowEmpty: $type === 'core')) {
                return null;
            }
            $seen[$group] = true;
        }

        return $this->catalog = $catalog;
    }

    private static function pruneOldGenerations(string $dataRoot, string $active): void
    {
        try {
            $root = realpath($dataRoot);
            if ($root === false || is_link($dataRoot)) {
                return;
            }
            foreach (new \DirectoryIterator($root) as $item) {
                $name = $item->getFilename();
                if ($item->isDot() || $item->isLink() || ! $item->isDir() || $name === $active
                    || ! preg_match('/^[a-f0-9]{32}$/', $name) || $item->getMTime() >= time() - 96 * 3600) {
                    continue;
                }
                $target = realpath($item->getPathname());
                if ($target !== false && dirname($target) === $root) {
                    $links = false;
                    foreach (new \RecursiveIteratorIterator(new \RecursiveDirectoryIterator($target, \FilesystemIterator::SKIP_DOTS), \RecursiveIteratorIterator::SELF_FIRST) as $child) {
                        if ($child->isLink()) {
                            $links = true;
                            break;
                        }
                    }
                    if (! $links) {
                        File::deleteDirectory($target);
                    }
                }
            }
        } catch (Throwable) {
            // Cleanup is best-effort and never changes the outcome of a published refresh.
        }
    }
}
