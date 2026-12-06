<?php

namespace App\Connector;

use App\Models\Connector;
use Illuminate\Support\Facades\URL;

final class ConnectorUpdateRelease
{
    public function eligible(Connector $connector): bool
    {
        $min = config('connector.update.min_version');
        $website = $connector->website;
        // Delivery is the server-side lease/execution state, including work not yet
        // durably recorded by a poller that crashed after receiving the response.
        if (! $website || $website->jobs()->where('status', JobStatus::Delivered)->exists()
            || $website->backups()->whereIn('status', ['queued', 'running', 'uploading', 'uploaded', 'verifying'])->exists()
            || $website->restores()->whereIn('status', ['awaiting_safety_backup', 'queued', 'restoring', 'recovery_queued', 'recovering', 'recovery_failed', 'manual_recovery_required'])->exists()) {
            return false;
        }

        return config('connector.update.enabled') === true
            && config('connector.update.rollout') === 'all'
            && is_string($connector->connector_version)
            && version_compare($connector->connector_version, config('connector.latest_version'), '<')
            && ($min === null || (is_string($min) && preg_match('/^\d+\.\d+\.\d+$/D', $min) && version_compare($connector->connector_version, $min, '>=')));
    }

    public function metadata(Connector $connector): ?array
    {
        if (! $this->eligible($connector)) {
            return null;
        }
        try {
            $package = app(ConnectorPackageArtifact::class)->verify();
        } catch (\RuntimeException) {
            return null;
        }
        $url = URL::temporarySignedRoute('api.v1.connector.release.download', now()->addMinutes(5), [
            'connector' => $connector->uuid, 'website' => $connector->website->uuid,
            'version' => $package['version'], 'sha256' => $package['package_sha256'],
        ]);
        if (parse_url($url, PHP_URL_SCHEME) !== 'https') {
            return null;
        }

        $header = (string) @file_get_contents(config('connector.plugin_source').'/wp-caregrid-connector.php');
        if (! preg_match('/^\s*\*\s*Requires PHP:\s*([0-9.]+)\s*$/m', $header, $php)
            || ! preg_match('/^\s*\*\s*Requires at least:\s*([0-9.]+)\s*$/m', $header, $wp)) {
            return null;
        }

        return ['size_bytes' => $package['size_bytes'], 'version' => $package['version'], 'sha256' => $package['package_sha256'],
            'signature' => $package['signature'], 'download_url' => $url,
            'requires_php' => $php[1], 'requires_wp' => $wp[1], 'auto_update_eligible' => true];
    }
}
