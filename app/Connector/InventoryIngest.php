<?php

namespace App\Connector;

use App\Backups\Scheduling\ScheduledBackupPlanner;
use App\Compatibility\CapabilitySnapshotStore;
use App\Models\Connector;
use App\Models\WebsiteInventory;
use App\Websites\AuditLog;
use Illuminate\Support\Carbon;
use Illuminate\Support\Facades\Validator;
use Illuminate\Validation\Rule;

/**
 * Validates and stores a site inventory. Only the listed fields are kept;
 * anything else a connector sends is discarded.
 */
final class InventoryIngest
{
    /** @return array<string, mixed> */
    public static function rules(string $prefix = ''): array
    {
        $version = ['nullable', 'string', 'max:32'];
        $license = [
            "{$prefix}plugins.*.license" => ['nullable', 'array'],
            "{$prefix}plugins.*.license.status" => ['required_with:'.$prefix.'plugins.*.license', Rule::enum(LicenseStatus::class)],
            "{$prefix}plugins.*.license.expires_at" => ['nullable', 'date'],
            "{$prefix}plugins.*.license.source" => ['nullable', 'string', 'max:64'],
        ];

        return [
            "{$prefix}core" => ['required', 'array'],
            "{$prefix}core.version" => ['required', 'string', 'max:32'],
            "{$prefix}core.update_available" => ['present', 'nullable', 'boolean'],
            "{$prefix}core.latest_version" => $version,
            "{$prefix}php_version" => ['required', 'string', 'max:32'],
            "{$prefix}plugins" => ['present', 'array', 'max:500'],
            "{$prefix}plugins.*.file" => ['required', 'string', 'max:191', 'regex:/^[A-Za-z0-9._-]+(\/[A-Za-z0-9._-]+)?\.php$/'],
            "{$prefix}plugins.*.slug" => ['nullable', 'string', 'max:191'],
            "{$prefix}plugins.*.name" => ['required', 'string', 'max:191'],
            "{$prefix}plugins.*.version" => $version,
            "{$prefix}plugins.*.active" => ['required', 'boolean'],
            "{$prefix}plugins.*.update_available" => ['present', 'nullable', 'boolean'],
            "{$prefix}plugins.*.new_version" => $version,
            "{$prefix}plugins.*.update_source" => ['nullable', 'string', 'max:64'],
            ...$license,
            "{$prefix}themes" => ['present', 'array', 'max:100'],
            "{$prefix}themes.*.stylesheet" => ['required', 'string', 'max:191', 'regex:/^[A-Za-z0-9._-]+$/'],
            "{$prefix}themes.*.name" => ['required', 'string', 'max:191'],
            "{$prefix}themes.*.version" => $version,
            "{$prefix}themes.*.active" => ['required', 'boolean'],
            "{$prefix}themes.*.update_available" => ['present', 'nullable', 'boolean'],
            "{$prefix}themes.*.new_version" => $version,
            "{$prefix}woocommerce" => ['nullable', 'array'],
            "{$prefix}woocommerce.installed" => ['required_with:'.$prefix.'woocommerce', 'boolean'],
            "{$prefix}woocommerce.active" => ['required_with:'.$prefix.'woocommerce', 'boolean'],
            "{$prefix}woocommerce.version" => $version,
            "{$prefix}collected_at" => ['nullable', 'date'],
            "{$prefix}compatibility" => ['nullable', 'array:schema_version,multisite,layout,root_symlink,filesystem,disk_free_bytes,database,extensions,php_limits,cron,restore_isolation_provider_id'],
            "{$prefix}compatibility.schema_version" => ['required_with:'.$prefix.'compatibility', 'integer', 'min:1', 'max:10'],
            "{$prefix}compatibility.multisite" => ['required_with:'.$prefix.'compatibility', 'boolean'],
            "{$prefix}compatibility.layout" => ['required_with:'.$prefix.'compatibility', Rule::in(['standard', 'multisite', 'bedrock', 'custom', 'unknown'])],
            "{$prefix}compatibility.root_symlink" => ['required_with:'.$prefix.'compatibility', 'boolean'],
            "{$prefix}compatibility.filesystem" => ['required_with:'.$prefix.'compatibility', 'array:read_root,read_content,writable_root,writable_content,write_probe,rename_probe'],
            "{$prefix}compatibility.filesystem.read_root" => ['required_with:'.$prefix.'compatibility', 'boolean'],
            "{$prefix}compatibility.filesystem.read_content" => ['required_with:'.$prefix.'compatibility', 'boolean'],
            "{$prefix}compatibility.filesystem.writable_root" => ['nullable', 'boolean'],
            "{$prefix}compatibility.filesystem.writable_content" => ['nullable', 'boolean'],
            "{$prefix}compatibility.filesystem.write_probe" => ['nullable', 'boolean'],
            "{$prefix}compatibility.filesystem.rename_probe" => ['nullable', 'boolean'],
            "{$prefix}compatibility.disk_free_bytes" => ['nullable', 'integer', 'min:0', 'max:'.PHP_INT_MAX],
            "{$prefix}compatibility.database" => ['required_with:'.$prefix.'compatibility', 'array:engine,version,charset,standard_prefix'],
            "{$prefix}compatibility.database.engine" => ['required_with:'.$prefix.'compatibility', Rule::in(['mysql', 'mariadb', 'unsupported', 'unknown'])],
            "{$prefix}compatibility.database.version" => ['nullable', 'string', 'max:64'],
            "{$prefix}compatibility.database.charset" => ['nullable', 'string', 'max:32'],
            "{$prefix}compatibility.database.standard_prefix" => ['nullable', 'boolean'],
            "{$prefix}compatibility.extensions" => ['required_with:'.$prefix.'compatibility', 'array:curl,openssl,sodium,zlib,mysqli'],
            "{$prefix}compatibility.extensions.*" => ['boolean'],
            "{$prefix}compatibility.php_limits" => ['nullable', 'array:memory_bytes,max_execution_seconds'],
            "{$prefix}compatibility.php_limits.memory_bytes" => ['nullable', 'integer', 'min:0', 'max:'.PHP_INT_MAX],
            "{$prefix}compatibility.php_limits.max_execution_seconds" => ['nullable', 'integer', 'min:0', 'max:86400'],
            "{$prefix}compatibility.cron" => ['nullable', 'array:wp_cron_disabled'],
            "{$prefix}compatibility.cron.wp_cron_disabled" => ['nullable', 'boolean'],
            "{$prefix}compatibility.restore_isolation_provider_id" => ['nullable', 'string', 'max:64', 'regex:/^[a-z0-9][a-z0-9._-]{0,63}$/D'],
        ];
    }

    /** @param  array<string, mixed>  $inventory */
    public function store(Connector $connector, array $inventory): WebsiteInventory
    {
        $data = Validator::make($inventory, self::rules())->validate();
        $website = $connector->website;
        $previous = $website->inventory?->plugins ?? [];

        $record = WebsiteInventory::updateOrCreate(['website_id' => $website->id], [
            'connector_id' => $connector->id,
            'core' => $data['core'],
            'plugins' => array_values($data['plugins']),
            'themes' => array_values($data['themes']),
            'woocommerce' => $data['woocommerce'] ?? null,
            'php_version' => $data['php_version'],
            'collected_at' => $data['collected_at'] ?? now(),
        ]);
        $record->refreshCounts();

        $connector->update(['last_inventory_at' => now()]);
        $website->update(['wordpress_version' => $data['core']['version'], 'php_version' => $data['php_version']]);
        $this->recordNewlyExpired($record, $previous);

        // Compatibility facts describe the environment when the Connector
        // collected the inventory, not when a delayed/replayed request arrived.
        // Missing or future timestamps cannot refresh high-impact readiness.
        $now = now();
        $collectedAt = isset($data['collected_at']) ? Carbon::parse($data['collected_at']) : null;
        $evidenceCheckedAt = $collectedAt !== null && $collectedAt->lessThanOrEqualTo($now)
            ? $collectedAt
            : $now->copy()->subSeconds((int) config('compatibility.dynamic_ttl_seconds') + 1);

        app(CapabilitySnapshotStore::class)->refresh(
            $website->fresh(),
            $connector->fresh(),
            $data['compatibility'] ?? null,
            $evidenceCheckedAt,
        );

        // A scheduled backup that was waiting for fresh evidence follows immediately (never throws into the ingest).
        app(ScheduledBackupPlanner::class)->evidenceRefreshed($website->fresh());

        return $record;
    }

    /**
     * A license reported as expired (by the plugin itself) that was not
     * expired before is audited once. Unknown is never treated as expired.
     *
     * @param  array<int, array<string, mixed>>  $previous
     */
    private function recordNewlyExpired(WebsiteInventory $inventory, array $previous): void
    {
        $wasExpired = collect($previous)->filter(fn (array $plugin) => ($plugin['license']['status'] ?? null) === LicenseStatus::Expired->value)->pluck('file')->all();

        foreach ($inventory->plugins as $plugin) {
            if (($plugin['license']['status'] ?? null) === LicenseStatus::Expired->value && ! in_array($plugin['file'], $wasExpired, true)) {
                AuditLog::record($inventory->website, 'license.expired', data: ['plugin' => $plugin['file'], 'expires_at' => $plugin['license']['expires_at'] ?? null]);
            }
        }
    }

    /**
     * Merge a license check into the stored plugin list. Plugins not in the
     * report keep their previous state.
     *
     * @param  array<int, array<string, mixed>>  $licenses
     */
    public function storeLicenses(Connector $connector, array $licenses): void
    {
        $data = Validator::make(['licenses' => $licenses], [
            'licenses' => ['array', 'max:500'],
            'licenses.*.file' => ['required', 'string', 'max:191'],
            'licenses.*.status' => ['required', Rule::enum(LicenseStatus::class)],
            'licenses.*.expires_at' => ['nullable', 'date'],
            'licenses.*.source' => ['nullable', 'string', 'max:64'],
        ])->validate()['licenses'];

        $inventory = $connector->website->inventory;

        if (! $inventory) {
            return;
        }

        $byFile = collect($data)->keyBy('file');
        $previous = $inventory->plugins;

        $inventory->update(['plugins' => collect($inventory->plugins)->map(function (array $plugin) use ($byFile) {
            if ($license = $byFile->get($plugin['file'])) {
                $plugin['license'] = collect($license)->only(['status', 'expires_at', 'source'])->all();
            }

            return $plugin;
        })->all()]);
        $inventory->refreshCounts();
        $this->recordNewlyExpired($inventory, $previous);
    }
}
