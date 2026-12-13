<?php

namespace App\Connector;

use App\Models\WebsiteInventory;
use App\Models\WebsiteJob;

/**
 * Why a plugin update found nothing to install, when the stored inventory proves the plugin's license is expired
 * (reported by the plugin itself). unknown and not_available are never turned into "expired".
 * It only reads; it never renews or changes a license.
 */
final class ExpiredLicenseNote
{
    /** @return array{source: ?string}|null */
    public static function forJob(WebsiteJob $job, ?WebsiteInventory $inventory): ?array
    {
        if ($job->type !== JobType::UpdatePlugin || $job->status !== JobStatus::Skipped || $job->result_code !== 'NO_UPDATE_AVAILABLE') {
            return null;
        }
        $file = JobQueue::updateTarget($job->payload ?? []);
        $plugin = collect($inventory?->plugins)->firstWhere('file', $file);
        if (! is_array($plugin) || ($plugin['license']['status'] ?? null) !== LicenseStatus::Expired->value) {
            return null;
        }
        $source = $plugin['license']['source'] ?? null;

        return ['source' => is_string($source) && preg_match('/^[A-Za-z0-9._ -]{1,64}$/D', $source) === 1 ? $source : null];
    }
}
