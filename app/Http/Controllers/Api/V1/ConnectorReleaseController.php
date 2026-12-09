<?php

namespace App\Http\Controllers\Api\V1;

use App\Connector\ConnectorPackageArtifact;
use App\Connector\ConnectorUpdateRelease;
use App\Models\Connector;
use Illuminate\Http\Request;

final class ConnectorReleaseController
{
    public function show(Request $request, ConnectorUpdateRelease $release)
    {
        return response()->json(['release' => $release->metadata($request->attributes->get('connector'))])->header('Cache-Control', 'private, no-store');
    }

    public function download(Request $request, string $connector, string $website, ConnectorUpdateRelease $release)
    {
        abort_unless($request->isSecure() && $request->hasValidSignature(), 403);
        $record = Connector::where('uuid', $connector)->where('status', Connector::ACTIVE)->firstOrFail();
        abort_unless($record->website && hash_equals($record->website->uuid, $website) && $release->eligible($record), 403);
        try {
            $package = app(ConnectorPackageArtifact::class)->verify();
        } catch (\RuntimeException) {
            abort(404);
        }
        abort_unless(hash_equals($package['version'], (string) $request->query('version')) && hash_equals($package['package_sha256'], (string) $request->query('sha256')), 403);

        // download() marks a file response public; this capability-URL package must never be.
        return response()->download($package['path'], 'wp-caregrid-connector-'.$package['version'].'.zip', ['Cache-Control' => 'private, no-store'])->setPrivate();
    }
}
