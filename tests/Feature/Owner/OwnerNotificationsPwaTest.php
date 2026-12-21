<?php

namespace Tests\Feature\Owner;

use App\Http\Middleware\SecurityHeaders;
use App\Models\MonitoringIncident;
use App\Models\OwnerNotificationPreference;
use App\Models\OwnerPushSubscription;
use App\Models\User;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Tests\Concerns\ActsAsOwner;
use Tests\TestCase;

/** The Owner notifications web app: alerts list, settings page, manifest, service worker, icons. */
final class OwnerNotificationsPwaTest extends TestCase
{
    use ActsAsOwner, RefreshDatabase;

    private const PRIVATE_KEY = 'test-private-key-never-print-9f3a1c';

    protected function setUp(): void
    {
        parent::setUp();
        config(['webpush.enabled' => true, 'webpush.vapid' => ['public_key' => 'test-public-key-abc', 'private_key' => self::PRIVATE_KEY, 'subject' => 'mailto:ops@example.test']]);
    }

    private function incident(string $severity, string $reason, string $subject = 'site-uuid-9876'): MonitoringIncident
    {
        return MonitoringIncident::query()->create([
            'incident_key' => hash('sha256', $severity.$reason.$subject), 'generation' => 1,
            'check_id' => 'platform.security-feed', 'scope' => 'platform', 'subject_type' => 'platform', 'subject_id' => $subject,
            'severity' => $severity, 'reason_code' => $reason, 'status' => 'open', 'opened_at' => now()->subHour(), 'last_observed_at' => now(),
        ]);
    }

    public function test_alerts_list_shows_open_incidents_critical_first_and_hides_resolved_ones(): void
    {
        $this->asOwner();
        $this->incident('warning', 'security.feed_stale');
        $this->incident('critical', 'database.unavailable');
        $resolved = $this->incident('critical', 'http.unreachable');
        $resolved->forceFill(['status' => 'resolved', 'resolved_at' => now()])->save();

        $html = $this->get(route('owner.notifications.alerts'))->assertOk()->getContent();

        $this->assertStringContainsString('data-severity="critical"', $html);
        $this->assertLessThan(strpos($html, 'data-severity="warning"'), strpos($html, 'data-severity="critical"'), 'critical first');
        $this->assertSame(2, substr_count($html, 'data-incident='));
        $this->assertStringNotContainsString('site-uuid-9876', $html, 'subject identifiers are not part of the list');
    }

    public function test_empty_state_and_manifest_link(): void
    {
        $this->asOwner();

        $html = $this->get(route('owner.notifications.alerts'))->assertOk()->getContent();

        $this->assertStringContainsString('data-testid="alerts-empty"', $html);
        $this->assertStringContainsString('rel="manifest" href="/owner/notifications/manifest.webmanifest" crossorigin="use-credentials"', $html);
        $this->assertStringContainsString('rel="apple-touch-icon" href="/owner/notifications/icons/icon-180.png"', $html);
        $this->assertStringContainsString('viewport-fit=cover', $html);
    }

    public function test_pages_manifest_and_service_worker_are_owner_only(): void
    {
        foreach (['owner.notifications.alerts', 'owner.notifications.preferences'] as $name) {
            $this->get(route($name))->assertRedirect(route('owner.login'));
        }
        foreach (['owner.notifications.manifest', 'owner.notifications.service-worker'] as $name) {
            $this->get(route($name))->assertUnauthorized();
        }
        $this->actingAs(User::factory()->create(['role' => User::ROLE_OPERATOR, 'email_verified_at' => now()]), 'owner');
        $this->get(route('owner.notifications.alerts'))->assertRedirect(route('owner.login'));
    }

    public function test_a_signed_out_background_fetch_never_becomes_the_page_after_sign_in(): void
    {
        $alerts = route('owner.notifications.alerts');
        $this->get($alerts)->assertRedirect(route('owner.login'));
        $this->get(route('owner.login'))->assertOk();

        foreach (['owner.notifications.service-worker', 'owner.notifications.manifest'] as $name) {
            $this->get(route($name), ['Accept' => '*/*'])->assertUnauthorized();
            $this->assertSame($alerts, session('url.intended'), $name);
            $this->assertSame(route('owner.login'), session()->previousUrl(), $name);
        }

        // Without a Referer the framework returns to the session's previous page: still the login form.
        $this->post(route('owner.login'), ['email' => 'nobody@example.test', 'password' => 'wrong-password'])
            ->assertRedirect(route('owner.login'));
    }

    public function test_a_signed_in_background_fetch_is_not_the_previous_page(): void
    {
        $this->asOwner();
        $preferences = route('owner.notifications.preferences');
        $this->get($preferences)->assertOk();

        foreach (['owner.notifications.service-worker', 'owner.notifications.manifest'] as $name) {
            $this->get(route($name), ['Accept' => '*/*'])->assertOk();
            $this->assertSame($preferences, session()->previousUrl(), $name);
        }
        $this->get('/owner/notifications/icons/icon-192.png')->assertOk();
        $this->assertSame($preferences, session()->previousUrl(), 'icon');
    }

    public function test_manifest_stays_under_owner_and_uses_the_brand(): void
    {
        $this->asOwner();

        $response = $this->get(route('owner.notifications.manifest'))->assertOk();
        $manifest = $response->json();

        $this->assertStringContainsString('application/manifest+json', $response->headers->get('Content-Type'));
        $this->assertSame('/owner/notifications/alerts', $manifest['start_url']);
        $this->assertSame('/owner/', $manifest['scope']);
        $this->assertSame('standalone', $manifest['display']);
        $this->assertSame('#17212B', $manifest['theme_color']);
        $this->assertSame('#F6F6F2', $manifest['background_color']);
        foreach ($manifest['icons'] as $icon) {
            $this->assertStringStartsWith('/owner/', $icon['src']);
            $this->get($icon['src'])->assertOk();
        }
    }

    public function test_service_worker_only_handles_push_and_never_caches(): void
    {
        $this->asOwner();

        $response = $this->get(route('owner.notifications.service-worker'))->assertOk();
        $js = $response->getContent();

        $this->assertStringContainsString('text/javascript', $response->headers->get('Content-Type'));
        $this->assertStringContainsString("addEventListener('push'", $js);
        $this->assertStringContainsString("addEventListener('notificationclick'", $js);
        foreach (["addEventListener('fetch'", 'caches.', 'CacheStorage', 'importScripts', 'XMLHttpRequest', 'fetch('] as $forbidden) {
            $this->assertStringNotContainsString($forbidden, $js, $forbidden);
        }
        $this->assertStringNotContainsString(self::PRIVATE_KEY, $js);
        $this->assertSame('/owner/notifications/', $response->headers->get('Service-Worker-Allowed'));
        $this->assertStringContainsString('no-store', $response->headers->get('Cache-Control'));
    }

    public function test_icons_are_public_brand_pngs_and_nothing_else_is_served(): void
    {
        foreach (['icon-180.png' => 180, 'icon-192.png' => 192, 'icon-512.png' => 512] as $file => $size) {
            $response = $this->get('/owner/notifications/icons/'.$file)->assertOk();
            $this->assertSame('image/png', $response->headers->get('Content-Type'));
            $this->assertSame($size, getimagesizefromstring($response->streamedContent())[0]);
        }
        foreach (['icon-1.png', '../sw.js', 'sw.js', 'icon-192.PNG'] as $file) {
            $this->get('/owner/notifications/icons/'.$file)->assertNotFound();
        }
    }

    public function test_settings_page_carries_only_the_public_vapid_key(): void
    {
        $this->asOwner();

        $response = $this->get(route('owner.notifications.preferences'))->assertOk();
        $html = $response->getContent();

        $this->assertStringContainsString('test-public-key-abc', $html);
        $this->assertStringNotContainsString(self::PRIVATE_KEY, $html);
        foreach (['toggle-critical-email', 'toggle-critical-push', 'toggle-warning-email', 'toggle-info-push', 'enable-push', 'send-test', 'ios-guide', 'unreachable-warning'] as $testId) {
            $this->assertStringContainsString('data-testid="'.$testId.'"', $html, $testId);
        }
        $this->assertStringContainsString('16.4', implode(' ', (array) __('owner_notifications.pwa.ios.steps')).__('owner_notifications.pwa.push.ios_intro'));
        $this->assertStringContainsString('no-store', $response->headers->get('Cache-Control'));
    }

    public function test_without_vapid_configuration_the_page_has_no_key_and_says_so(): void
    {
        config(['webpush.enabled' => false]);
        $this->asOwner();

        $html = $this->get(route('owner.notifications.preferences'))->assertOk()->getContent();

        $this->assertStringNotContainsString('test-public-key-abc', $html);
        $this->assertStringContainsString('publicKey: null', $html);
        $this->assertStringContainsString('data-testid="push-not-configured"', $html);
    }

    public function test_pages_load_nothing_from_outside_and_the_csp_allows_the_worker_and_manifest(): void
    {
        $this->asOwner();
        config(['http.csp.mode' => 'enforce']);

        foreach (['owner.notifications.alerts', 'owner.notifications.preferences'] as $name) {
            $html = $this->get(route($name))->assertOk()->getContent();
            $this->assertSame(0, preg_match('~(?:src|href)="https?://(?!localhost)~i', $html), 'no external resource in '.$name);
            $this->assertStringNotContainsString('cdn', strtolower($html));
        }

        $policy = SecurityHeaders::policy('abc');
        $this->assertStringContainsString("default-src 'self'", $policy); // manifest-src and worker-src fall back to it
        $this->assertStringContainsString("connect-src 'self'", $policy);
        foreach (['worker-src', 'manifest-src'] as $directive) {
            $this->assertStringNotContainsString($directive, $policy, 'the defaults already allow same-origin');
        }
        $this->assertDoesNotMatchRegularExpression('~https?://~', $policy);
    }

    public function test_settings_are_isolated_between_owners_in_the_ui_json(): void
    {
        $other = $this->owner();
        (new OwnerNotificationPreference)->forceFill(['user_id' => $other->id, 'warning_email' => false, 'warning_push' => true, 'push_customized' => true])->save();
        (new OwnerPushSubscription)->forceFill([
            'user_id' => $other->id, 'endpoint_hash' => OwnerPushSubscription::hashEndpoint('https://web.push.apple.com/zz'),
            'endpoint' => 'https://web.push.apple.com/zz', 'public_key' => 'k', 'auth_token' => 'a', 'device_name' => 'Other phone',
        ])->save();
        $this->asOwner();

        $json = $this->getJson(route('owner.notifications.settings.show'))->assertOk()->json();

        $this->assertTrue($json['preferences']['warning']['email']);
        $this->assertSame([], $json['devices']);
        $this->assertStringNotContainsString('Other phone', $this->get(route('owner.notifications.preferences'))->getContent());
    }

    public function test_the_browser_form_override_updates_settings_and_the_remove_route_is_scoped(): void
    {
        $other = $this->owner();
        $theirs = (new OwnerPushSubscription)->forceFill([
            'user_id' => $other->id, 'endpoint_hash' => OwnerPushSubscription::hashEndpoint('https://web.push.apple.com/zz'),
            'endpoint' => 'https://web.push.apple.com/zz', 'public_key' => 'k', 'auth_token' => 'a',
        ]);
        $theirs->save();
        $this->asOwner();

        $this->post('/owner/notifications/settings', [
            '_method' => 'PUT',
            'critical_email' => '1', 'critical_push' => '0', 'warning_email' => '0', 'warning_push' => '0', 'info_email' => '1', 'info_push' => '0',
        ], ['Accept' => 'application/json'])->assertOk()->assertJsonPath('preferences.warning.email', false)->assertJsonPath('unreachable_severities', ['warning']);

        $this->postJson('/owner/notifications/push-subscriptions/'.$theirs->id.'/remove')->assertNotFound();
        $this->assertSame(1, OwnerPushSubscription::query()->count());
    }
}
