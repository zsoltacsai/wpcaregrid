<?php

namespace Tests\Feature\Owner;

use App\Connector\HealthStatus;
use App\Mail\MonitoringIncidentMail;
use App\Models\MonitoringAlertDelivery;
use App\Models\OwnerNotificationPreference;
use App\Models\OwnerPushSubscription;
use App\Models\User;
use App\Monitoring\MonitoringEngine;
use App\Monitoring\MonitoringObservation;
use App\Monitoring\MonitoringReason;
use App\Monitoring\MonitoringScope;
use App\Monitoring\MonitoringSeverity;
use App\Notifications\Owner\Push\PushMessage;
use App\Notifications\Owner\Push\PushOutcome;
use App\Notifications\Owner\Push\WebPushSender;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Mail;
use Tests\Concerns\ActsAsOwner;
use Tests\TestCase;

/** Owner notification preferences, push devices and the single alert routing decision. */
final class OwnerNotificationsTest extends TestCase
{
    use ActsAsOwner, RefreshDatabase;

    private const ENDPOINT = 'https://fcm.googleapis.com/fcm/send/abc123';

    private FakeSender $sender;

    private string $privateKey;

    protected function setUp(): void
    {
        parent::setUp();
        $this->privateKey = 'test-private-key-never-print-9f3a1c';
        config(['webpush.enabled' => true, 'webpush.vapid' => ['public_key' => 'test-public-key', 'private_key' => $this->privateKey, 'subject' => 'mailto:ops@example.test']]);
        $this->sender = new FakeSender;
        $this->app->instance(WebPushSender::class, $this->sender);
    }

    private function subscription(string $endpoint = self::ENDPOINT): array
    {
        return ['endpoint' => $endpoint, 'keys' => ['p256dh' => 'BPublicKeyValue_-1', 'auth' => 'AuthSecret_-1'], 'device_name' => 'iPhone'];
    }

    private function prefs(array $over = []): array
    {
        return $over + [
            'critical_email' => true, 'critical_push' => true,
            'warning_email' => true, 'warning_push' => true,
            'info_email' => true, 'info_push' => true,
        ];
    }

    private function observation(MonitoringSeverity $severity = MonitoringSeverity::Warning, string $reason = MonitoringReason::SECURITY_FEED_STALE): MonitoringObservation
    {
        return new MonitoringObservation(
            'platform.security-feed', MonitoringScope::Platform, 'platform', 'vulnerability-feed',
            HealthStatus::Attention, $severity, $reason, 'vulnerability_source', ['available' => false], now(), 86400, 1, 1,
        );
    }

    public function test_defaults_keep_todays_behaviour_email_on_push_off(): void
    {
        $owner = $this->asOwner();

        $state = $this->getJson(route('owner.notifications.settings.show'))->assertOk()->json();

        foreach (['critical', 'warning', 'info'] as $severity) {
            $this->assertTrue($state['preferences'][$severity]['email']);
            $this->assertFalse($state['preferences'][$severity]['push']);
        }
        $this->assertSame([], $state['devices']);
        $this->assertSame([], $state['unreachable_severities']);
        $this->assertSame(0, OwnerNotificationPreference::query()->where('user_id', $owner->id)->count());
    }

    public function test_critical_cannot_have_both_channels_switched_off_but_other_severities_can(): void
    {
        $this->asOwner();

        $this->putJson(route('owner.notifications.settings.update'), $this->prefs(['critical_email' => false, 'critical_push' => false]))
            ->assertStatus(422)->assertJsonValidationErrors('critical_email');

        $this->putJson(route('owner.notifications.settings.update'), $this->prefs(['info_email' => false, 'info_push' => false]))
            ->assertOk()->assertJsonPath('unreachable_severities', ['info']);
    }

    public function test_settings_are_bound_to_the_signed_in_owner_and_cannot_name_another_user(): void
    {
        $other = $this->owner();
        (new OwnerNotificationPreference)->forceFill(['user_id' => $other->id, 'warning_email' => false, 'warning_push' => true])->save();
        $mine = $this->asOwner();

        $this->putJson(route('owner.notifications.settings.update'), $this->prefs(['user_id' => $other->id, 'warning_email' => true]))->assertOk();

        $this->assertFalse((bool) OwnerNotificationPreference::query()->where('user_id', $other->id)->value('warning_email'));
        $this->assertTrue((bool) OwnerNotificationPreference::query()->where('user_id', $mine->id)->value('warning_email'));
        $this->getJson(route('owner.notifications.settings.show'))->assertJsonPath('preferences.warning.email', true);
    }

    public function test_subscription_is_stored_encrypted_and_never_returned(): void
    {
        $owner = $this->asOwner();

        $response = $this->postJson(route('owner.notifications.push-subscriptions.store'), $this->subscription())->assertCreated();

        $raw = DB::table('owner_push_subscriptions')->first();
        $this->assertStringNotContainsString('fcm.googleapis.com', $raw->endpoint);
        $this->assertStringNotContainsString('AuthSecret_-1', $raw->auth_token);
        $this->assertStringNotContainsString('BPublicKeyValue_-1', $raw->public_key);
        $this->assertSame(self::ENDPOINT, OwnerPushSubscription::query()->firstOrFail()->endpoint);
        $this->assertSame($owner->id, (int) $raw->user_id);
        $this->assertStringNotContainsString('fcm.googleapis.com', $response->getContent());
        $this->assertStringNotContainsString('AuthSecret_-1', $response->getContent());
        $this->assertStringNotContainsString($this->privateKey, $response->getContent());
        $this->assertStringNotContainsString('endpoint', json_encode(OwnerPushSubscription::query()->firstOrFail()->toArray()));
        $this->assertSame('iPhone', $response->json('devices.0.device_name'));

        // First device turns push on once; repeated registration of the same endpoint is not a second device.
        $response->assertJsonPath('preferences.critical.push', true);
        $this->postJson(route('owner.notifications.push-subscriptions.store'), $this->subscription())->assertOk();
        $this->assertSame(1, OwnerPushSubscription::query()->count());
    }

    public function test_push_endpoint_must_be_https_and_a_known_push_service(): void
    {
        $this->asOwner();

        foreach (['http://fcm.googleapis.com/x', 'https://127.0.0.1/x', 'https://evil.example/x', 'https://fcm.googleapis.com.evil.example/x', 'https://user@fcm.googleapis.com/x', 'https://fcm.googleapis.com:8443/x'] as $endpoint) {
            $this->postJson(route('owner.notifications.push-subscriptions.store'), $this->subscription($endpoint))->assertStatus(422);
        }
        $this->assertSame(0, OwnerPushSubscription::query()->count());
        foreach (['https://updates.push.services.mozilla.com/wpush/v2/x', 'https://web.push.apple.com/x', 'https://wns2.notify.windows.com/x'] as $endpoint) {
            $this->postJson(route('owner.notifications.push-subscriptions.store'), $this->subscription($endpoint))->assertSuccessful();
        }
    }

    public function test_subscriptions_are_isolated_between_users(): void
    {
        $other = $this->owner();
        $theirs = (new OwnerPushSubscription)->forceFill([
            'user_id' => $other->id, 'endpoint_hash' => OwnerPushSubscription::hashEndpoint('https://web.push.apple.com/t'),
            'endpoint' => 'https://web.push.apple.com/t', 'public_key' => 'k', 'auth_token' => 'a',
        ]);
        $theirs->save();
        $this->asOwner();

        $this->deleteJson(route('owner.notifications.push-subscriptions.destroy', $theirs->id))->assertNotFound();
        $this->assertSame(1, OwnerPushSubscription::query()->count());
        $this->getJson(route('owner.notifications.settings.show'))->assertJsonPath('devices', []);

        // The same endpoint may exist for another login without clashing.
        $this->postJson(route('owner.notifications.push-subscriptions.store'), $this->subscription('https://web.push.apple.com/t'))->assertCreated();
        $this->assertSame(2, OwnerPushSubscription::query()->count());
    }

    public function test_customers_operators_and_guests_have_no_access(): void
    {
        $this->getJson(route('owner.notifications.settings.show'))->assertUnauthorized();
        $this->actingAs(User::factory()->create(['role' => User::ROLE_OPERATOR, 'email_verified_at' => now()]), 'owner');
        $this->getJson(route('owner.notifications.settings.show'))->assertRedirect(route('owner.login'));
    }

    public function test_push_is_unavailable_without_vapid_configuration(): void
    {
        config(['webpush.enabled' => false]);
        $this->asOwner();

        $this->postJson(route('owner.notifications.push-subscriptions.store'), $this->subscription())->assertStatus(409);
        $this->postJson(route('owner.notifications.push-test'))->assertStatus(409);
        $this->getJson(route('owner.notifications.settings.show'))->assertJsonPath('push.public_key', null);
    }

    public function test_dispatch_email_off_sends_push_only(): void
    {
        Mail::fake();
        $owner = $this->asOwner(['email_verified_at' => now()]);
        $this->postJson(route('owner.notifications.push-subscriptions.store'), $this->subscription())->assertCreated();
        $this->putJson(route('owner.notifications.settings.update'), $this->prefs(['warning_email' => false]))->assertOk();

        app(MonitoringEngine::class)->record($this->observation());
        $this->artisan('monitoring:deliver-alerts')->assertSuccessful();

        Mail::assertNothingSent();
        $this->assertSame(0, MonitoringAlertDelivery::query()->where('channel', 'email')->count());
        $this->assertCount(1, $this->sender->sent);
        $this->assertSame('sent', MonitoringAlertDelivery::query()->where('channel', 'push')->where('recipient_user_id', $owner->id)->value('status'));
    }

    public function test_dispatch_push_off_sends_email_only(): void
    {
        Mail::fake();
        $this->asOwner(['email_verified_at' => now()]);
        $this->postJson(route('owner.notifications.push-subscriptions.store'), $this->subscription())->assertCreated();
        $this->putJson(route('owner.notifications.settings.update'), $this->prefs(['warning_push' => false]))->assertOk();

        app(MonitoringEngine::class)->record($this->observation());
        $this->artisan('monitoring:deliver-alerts')->assertSuccessful();

        Mail::assertSent(MonitoringIncidentMail::class, 1);
        $this->assertSame([], $this->sender->sent);
        $this->assertSame(0, MonitoringAlertDelivery::query()->where('channel', 'push')->count());
    }

    public function test_default_owner_without_device_keeps_getting_email_only(): void
    {
        Mail::fake();
        $this->owner(['email_verified_at' => now()]);

        app(MonitoringEngine::class)->record($this->observation());
        $this->artisan('monitoring:deliver-alerts')->assertSuccessful();

        Mail::assertSent(MonitoringIncidentMail::class, 1);
        $this->assertSame([], $this->sender->sent);
    }

    public function test_critical_alert_is_never_silenced_when_push_cannot_be_delivered(): void
    {
        Mail::fake();
        $owner = $this->owner(['email_verified_at' => now()]);
        // Stored directly: e-mail off for critical with push on but no device (the API would not allow both off).
        (new OwnerNotificationPreference)->forceFill(['user_id' => $owner->id, 'critical_email' => false, 'critical_push' => true, 'push_customized' => true])->save();

        app(MonitoringEngine::class)->record($this->observation(MonitoringSeverity::Critical));
        $this->artisan('monitoring:deliver-alerts')->assertSuccessful();

        Mail::assertSent(MonitoringIncidentMail::class, 1);
    }

    public function test_critical_alert_falls_back_to_email_when_every_push_fails(): void
    {
        Mail::fake();
        $owner = $this->asOwner(['email_verified_at' => now()]);
        $this->postJson(route('owner.notifications.push-subscriptions.store'), $this->subscription())->assertCreated();
        $this->putJson(route('owner.notifications.settings.update'), $this->prefs(['critical_email' => false]))->assertOk();
        $this->sender->outcome = PushOutcome::Failed;

        app(MonitoringEngine::class)->record($this->observation(MonitoringSeverity::Critical));
        $this->artisan('monitoring:deliver-alerts')->assertSuccessful();

        Mail::assertSent(MonitoringIncidentMail::class, 1);
        $this->assertSame('failed', MonitoringAlertDelivery::query()->where('channel', 'push')->value('status'));
        $this->assertSame(1, OwnerPushSubscription::query()->where('user_id', $owner->id)->count(), 'a transient failure keeps the device');
    }

    public function test_warning_with_all_channels_off_is_not_sent_but_the_ui_warns(): void
    {
        Mail::fake();
        $this->asOwner(['email_verified_at' => now()]);
        $this->putJson(route('owner.notifications.settings.update'), $this->prefs(['warning_email' => false, 'warning_push' => false]))
            ->assertOk()->assertJsonPath('unreachable_severities', ['warning']);

        app(MonitoringEngine::class)->record($this->observation());
        $this->artisan('monitoring:deliver-alerts')->assertSuccessful();

        Mail::assertNothingSent();
        $this->assertSame([], $this->sender->sent);
    }

    public function test_one_alert_is_pushed_once_however_often_delivery_runs(): void
    {
        $this->asOwner(['email_verified_at' => now()]);
        $this->postJson(route('owner.notifications.push-subscriptions.store'), $this->subscription())->assertCreated();

        app(MonitoringEngine::class)->record($this->observation());
        app(MonitoringEngine::class)->record($this->observation());
        $this->artisan('monitoring:deliver-alerts')->assertSuccessful();
        $this->artisan('monitoring:deliver-alerts')->assertSuccessful();

        $this->assertCount(1, $this->sender->sent);
    }

    public function test_each_owner_follows_their_own_preferences(): void
    {
        Mail::fake();
        $a = $this->owner(['email_verified_at' => now(), 'email' => 'a@example.test']);
        $b = $this->owner(['email_verified_at' => now(), 'email' => 'b@example.test']);
        (new OwnerNotificationPreference)->forceFill(['user_id' => $b->id, 'warning_email' => false, 'warning_push' => false, 'push_customized' => true])->save();

        app(MonitoringEngine::class)->record($this->observation());
        $this->artisan('monitoring:deliver-alerts')->assertSuccessful();

        Mail::assertSent(MonitoringIncidentMail::class, 1);
        Mail::assertSent(MonitoringIncidentMail::class, fn ($mail) => $mail->hasTo('a@example.test'));
        $this->assertSame(1, MonitoringAlertDelivery::query()->where('recipient_user_id', $b->id)->where('channel', 'in_app')->count());
    }

    public function test_gone_endpoints_are_removed_and_failures_are_counted(): void
    {
        $owner = $this->asOwner(['email_verified_at' => now()]);
        $this->postJson(route('owner.notifications.push-subscriptions.store'), $this->subscription())->assertCreated();
        $this->postJson(route('owner.notifications.push-subscriptions.store'), $this->subscription('https://web.push.apple.com/gone'))->assertCreated();
        $this->sender->outcomes = ['https://web.push.apple.com/gone' => PushOutcome::Gone, self::ENDPOINT => PushOutcome::Failed];

        app(MonitoringEngine::class)->record($this->observation());
        $this->artisan('monitoring:deliver-alerts')->assertSuccessful();

        $remaining = OwnerPushSubscription::query()->where('user_id', $owner->id)->get();
        $this->assertCount(1, $remaining);
        $this->assertSame(self::ENDPOINT, $remaining->first()->endpoint);
        $this->assertSame(1, $remaining->first()->failure_count);
        $this->assertNotNull($remaining->first()->last_failure_at);
        $this->assertSame('failed', MonitoringAlertDelivery::query()->where('channel', 'push')->value('status'));
    }

    public function test_successful_push_records_last_success(): void
    {
        $this->asOwner(['email_verified_at' => now()]);
        $this->postJson(route('owner.notifications.push-subscriptions.store'), $this->subscription())->assertCreated();

        $this->postJson(route('owner.notifications.push-test'))->assertOk()->assertJsonPath('result.sent', 1);

        $this->assertNotNull(OwnerPushSubscription::query()->firstOrFail()->last_success_at);
    }

    public function test_push_payload_is_minimal_and_not_sensitive(): void
    {
        $this->asOwner(['email_verified_at' => now()]);
        $this->postJson(route('owner.notifications.push-subscriptions.store'), $this->subscription())->assertCreated();

        app(MonitoringEngine::class)->record(new MonitoringObservation(
            'website.http', MonitoringScope::Website, 'website', 'site-uuid-1234',
            HealthStatus::Critical, MonitoringSeverity::Critical, MonitoringReason::HTTP_UNREACHABLE,
            'active_probe', ['error_category' => 'http.unreachable'], now(), 300, 1, 1,
        ));
        $this->artisan('monitoring:deliver-alerts')->assertSuccessful();

        $this->assertCount(1, $this->sender->sent);
        $json = $this->sender->sent[0]->toJson();
        $payload = json_decode($json, true);
        $this->assertSame(['title', 'body', 'url'], array_keys($payload));
        $this->assertSame('/owner/monitoring', $payload['url']);
        foreach (['site-uuid-1234', 'website.http', $this->privateKey, 'fcm.googleapis.com'] as $needle) {
            $this->assertStringNotContainsString($needle, $json);
        }
        $this->assertLessThan(300, strlen($json));
    }

    public function test_vapid_private_key_is_never_exposed(): void
    {
        $this->asOwner();
        $this->postJson(route('owner.notifications.push-subscriptions.store'), $this->subscription())->assertCreated();

        foreach ([
            $this->getJson(route('owner.notifications.settings.show')),
            $this->postJson(route('owner.notifications.push-test')),
            $this->putJson(route('owner.notifications.settings.update'), $this->prefs()),
        ] as $response) {
            $this->assertStringNotContainsString($this->privateKey, $response->getContent());
        }
        $this->assertSame(config('webpush.vapid.public_key'), $this->getJson(route('owner.notifications.settings.show'))->json('push.public_key'));
    }

    public function test_generate_command_prints_a_usable_key_pair_once(): void
    {
        if (@openssl_pkey_new(['curve_name' => 'prime256v1', 'private_key_type' => OPENSSL_KEYTYPE_EC]) === false) {
            $this->markTestSkipped('This PHP/OpenSSL build cannot create EC keys.');
        }
        $this->artisan('webpush:generate-vapid-keys')
            ->expectsOutputToContain('VAPID_PUBLIC_KEY=')
            ->expectsOutputToContain('VAPID_PRIVATE_KEY=')
            ->assertSuccessful();
    }

    public function test_config_enables_push_only_with_all_three_valid_values(): void
    {
        $load = function (array $env): bool {
            foreach (['VAPID_PUBLIC_KEY', 'VAPID_PRIVATE_KEY', 'VAPID_SUBJECT'] as $key) {
                putenv($key.(isset($env[$key]) ? '='.$env[$key] : ''));
                unset($_ENV[$key], $_SERVER[$key]);
                if (isset($env[$key])) {
                    $_ENV[$key] = $_SERVER[$key] = $env[$key];
                }
            }

            return (bool) (require base_path('config/webpush.php'))['enabled'];
        };
        try {
            $this->assertTrue($load(['VAPID_PUBLIC_KEY' => 'pub', 'VAPID_PRIVATE_KEY' => 'priv', 'VAPID_SUBJECT' => 'mailto:a@example.test']));
            $this->assertFalse($load(['VAPID_PUBLIC_KEY' => 'pub', 'VAPID_PRIVATE_KEY' => 'priv', 'VAPID_SUBJECT' => 'ops@example.test']));
            $this->assertFalse($load(['VAPID_PUBLIC_KEY' => 'pub', 'VAPID_SUBJECT' => 'mailto:a@example.test']));
            $this->assertFalse($load([]));
        } finally {
            $load([]);
        }
    }
}

final class FakeSender implements WebPushSender
{
    /** @var list<PushMessage> */
    public array $sent = [];

    public PushOutcome $outcome = PushOutcome::Sent;

    /** @var array<string, PushOutcome> */
    public array $outcomes = [];

    public function send(OwnerPushSubscription $subscription, PushMessage $message): PushOutcome
    {
        $outcome = $this->outcomes[$subscription->endpoint] ?? $this->outcome;
        if ($outcome === PushOutcome::Sent) {
            $this->sent[] = $message;
        }

        return $outcome;
    }
}
