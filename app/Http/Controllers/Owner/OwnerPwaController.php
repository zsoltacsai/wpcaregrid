<?php

namespace App\Http\Controllers\Owner;

use App\Http\Controllers\Controller;
use App\Models\MonitoringIncident;
use App\Notifications\Owner\OwnerAlertChannels;
use App\Release\ProductionOwnerProfile;
use Illuminate\Contracts\View\View;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Response;
use Illuminate\Support\Facades\File;
use Symfony\Component\HttpFoundation\BinaryFileResponse;

/**
 * The Owner notifications web app (docs/OWNER_NOTIFICATIONS.md): an alerts list, the settings page, the web app
 * manifest, the service worker and the icons. The service worker only receives push; nothing is cached offline.
 */
final class OwnerPwaController extends Controller
{
    private const ICONS = ['icon-180.png', 'icon-192.png', 'icon-512.png'];

    public function alerts(): View
    {
        return view('owner.notifications.alerts', [
            'incidents' => MonitoringIncident::query()->where('status', 'open')
                ->orderByRaw("case severity when 'critical' then 0 when 'warning' then 1 else 2 end")
                ->latest('last_observed_at')->limit(50)->get(),
            'monitoringReachable' => $this->reachable('owner.monitoring.index'),
        ]);
    }

    public function preferences(OwnerAlertChannels $channels): View
    {
        return view('owner.notifications.preferences', [
            // The public key is public by design; the private key is never passed to a view.
            'vapidPublicKey' => $channels->enabled() ? config('webpush.vapid.public_key') : null,
            'monitoringReachable' => $this->reachable('owner.monitoring.index'),
        ]);
    }

    public function manifest(): JsonResponse
    {
        return response()->json([
            'name' => 'WP CareGrid Owner',
            'short_name' => 'CareGrid',
            'description' => __('owner_notifications.pwa.manifest_description'),
            'id' => '/owner/notifications/alerts',
            'start_url' => '/owner/notifications/alerts',
            'scope' => '/owner/',
            'display' => 'standalone',
            'background_color' => '#F6F6F2',
            'theme_color' => '#17212B',
            'icons' => [
                ['src' => '/owner/notifications/icons/icon-192.png', 'sizes' => '192x192', 'type' => 'image/png'],
                ['src' => '/owner/notifications/icons/icon-512.png', 'sizes' => '512x512', 'type' => 'image/png'],
            ],
        ], 200, ['Content-Type' => 'application/manifest+json', 'Cache-Control' => 'no-cache, private']);
    }

    public function serviceWorker(): Response
    {
        return response(File::get(resource_path('owner-pwa/sw.js')), 200, [
            'Content-Type' => 'text/javascript; charset=utf-8',
            'Cache-Control' => 'no-cache, private',
            'Service-Worker-Allowed' => '/owner/notifications/',
        ]);
    }

    /** Brand icons carry nothing private, and iOS fetches them without a session, so they need no login. */
    public function icon(string $file): BinaryFileResponse
    {
        abort_unless(in_array($file, self::ICONS, true), 404);

        return response()->file(resource_path('owner-pwa/'.$file), ['Content-Type' => 'image/png', 'Cache-Control' => 'public, max-age=86400']);
    }

    private function reachable(string $route): bool
    {
        return config('marketing_release.profile') !== 'production_owner'
            || app(ProductionOwnerProfile::class)->allowsNavigation($route);
    }
}
