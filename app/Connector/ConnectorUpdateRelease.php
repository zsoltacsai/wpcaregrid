<?php

namespace App\Connector;

use App\Models\Connector;
use Illuminate\Support\Facades\URL;

final class ConnectorUpdateRelease
{
    public function eligible(Connector $connector): bool
    {
        $min = config('connector.update.min_version');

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

        return ['version' => $package['version'], 'sha256' => $package['package_sha256'],
            'signature' => $package['signature'], 'download_url' => $url,
            'requires_php' => '8.1', 'requires_wp' => '6.4', 'auto_update_eligible' => true];
    }
}
