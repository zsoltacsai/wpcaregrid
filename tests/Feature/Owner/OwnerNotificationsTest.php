<?php

namespace Tests\Feature\Owner;

use App\Connector\HealthStatus;
use App\Mail\MonitoringIncidentMail;
use App\Models\MonitoringAlertDelivery;
use App\Models\MonitoringIncident;
use App\Models\MonitoringTransition;
use App\Models\OwnerNotificationPreference;
use App\Models\OwnerPushSubscription;
use App\Models\User;
use App\Monitoring\MonitoringEngine;
use App\Monitoring\MonitoringObservation;
use App\Monitoring\MonitoringReason;
use App\Monitoring\MonitoringScope;
use App\Monitoring\MonitoringSeverity;
use App\Notifications\Owner\Push\MinishlinkWebPushSender;
use App\Notifications\Owner\Push\PushMessage;
use App\Notifications\Owner\Push\PushOutcome;
use App\Notifications\Owner\Push\WebPushSender;
use GuzzleHttp\Client;
use GuzzleHttp\Handler\MockHandler;
use GuzzleHttp\HandlerStack;
use GuzzleHttp\Middleware;
use GuzzleHttp\Psr7\Response;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Arr;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Mail;
use Tests\Concerns\ActsAsOwner;
use Tests\TestCase;

/** Owner notification preferences, push devices and the single alert routing decision. */
final class OwnerNotificationsTest extends TestCase
{
    use ActsAsOwner, RefreshDatabase;

    private const ENDPOINT = 'https://fcm.googleapis.com/fcm/send/abc123';

    // Shape-valid, obviously fake: 65-byte uncompressed point and 16-byte auth secret (base64url).
    private const P256DH = 'BAICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgI';

    private const AUTH = 'AwMDAwMDAwMDAwMDAwMDAw';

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
        return ['endpoint' => $endpoint, 'keys' => ['p256dh' => self::P256DH, 'auth' => self::AUTH], 'device_name' => 'iPhone'];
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
        $this->assertStringNotContainsString(self::AUTH, $raw->auth_token);
        $this->assertStringNotContainsString(self::P256DH, $raw->public_key);
        $this->assertSame(self::ENDPOINT, OwnerPushSubscription::query()->firstOrFail()->endpoint);
        $this->assertSame($owner->id, (int) $raw->user_id);
        $this->assertStringNotContainsString('fcm.googleapis.com', $response->getContent());
        $this->assertStringNotContainsString(self::AUTH, $response->getContent());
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

        foreach (['http://fcm.googleapis.com/x', 'https://127.0.0.1/x', 'https://evil.example/x', 'https://fcm.googleapis.com.evil.example/x', 'https://user@fcm.googleapis.com/x', 'https://fcm.googleapis.com:8443/x', 'https://evilpush.apple.com/x', 'https://xpush.apple.com/x', 'https://push.apple.com.evil.com/x', 'https://evilfcm.googleapis.com/x', 'https://sub.fcm.googleapis.com/x', 'https://fcm.googleapis.com./x'] as $endpoint) {
            $this->postJson(route('owner.notifications.push-subscriptions.store'), $this->subscription($endpoint))->assertStatus(422);
        }
        $this->assertSame(0, OwnerPushSubscription::query()->count());
        foreach (['https://updates.push.services.mozilla.com/wpush/v2/x', 'https://web.push.apple.com/x', 'https://push.apple.com/x', 'https://wns2.notify.windows.com/x'] as $endpoint) {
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

        $this->postJson(route('owner.notifications.push-subscriptions.destroy', $theirs->id))->assertNotFound();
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
        $this->sender->outcomes = ['https://web.push.apple.com/gone' => PushOutcome::Gone, self::ENDPOINT => PushOutcome::Rejected];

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
        $this->assertSame('/owner/notifications/alerts', $payload['url']);
        foreach (['site-uuid-1234', 'website.http', $this->privateKey, 'fcm.googleapis.com'] as $needle) {
            $this->assertStringNotContainsString($needle, $json);
        }
        $this->assertLessThan(300, strlen($json));
    }

    private function interruptedCriticalPush(bool $critical): MonitoringAlertDelivery
    {
        $owner = $this->owner(['email_verified_at' => now()]);
        (new OwnerNotificationPreference)->forceFill(['user_id' => $owner->id, 'critical_email' => false, 'critical_push' => true, 'warning_email' => false, 'warning_push' => true, 'push_customized' => true])->save();
        (new OwnerPushSubscription)->forceFill([
            'user_id' => $owner->id, 'endpoint_hash' => OwnerPushSubscription::hashEndpoint(self::ENDPOINT),
            'endpoint' => self::ENDPOINT, 'public_key' => 'k', 'auth_token' => 'a',
        ])->save();
        app(MonitoringEngine::class)->record($this->observation($critical ? MonitoringSeverity::Critical : MonitoringSeverity::Warning));
        $push = MonitoringAlertDelivery::query()->where('channel', 'push')->firstOrFail();
        // A worker claimed the push and died.
        $push->forceFill(['status' => 'sending', 'attempts' => 1, 'last_attempt_at' => now()->subMinutes(30)])->save();

        return $push;
    }

    public function test_an_interrupted_critical_push_gets_its_email_exactly_once(): void
    {
        Mail::fake();
        $push = $this->interruptedCriticalPush(true);
        $this->assertSame(0, MonitoringAlertDelivery::query()->where('channel', 'email')->count());

        $this->artisan('monitoring:deliver-alerts')->assertSuccessful();
        $this->artisan('monitoring:deliver-alerts')->assertSuccessful();

        $this->assertSame('delivery_interrupted', $push->refresh()->failure_code);
        $this->assertSame([], $this->sender->sent, 'the interrupted push is not replayed');
        $this->assertSame(1, MonitoringAlertDelivery::query()->where('channel', 'email')->count());
        Mail::assertSent(MonitoringIncidentMail::class, 1);
    }

    public function test_the_critical_fallback_is_repeatable_after_a_crash_between_closing_push_and_creating_email(): void
    {
        Mail::fake();
        $push = $this->interruptedCriticalPush(true);
        $push->forceFill(['status' => 'failed', 'failure_code' => 'push_failed'])->save(); // closed, but the e-mail row was never created

        $this->artisan('monitoring:deliver-alerts')->assertSuccessful();

        Mail::assertSent(MonitoringIncidentMail::class, 1);
    }

    public function test_an_interrupted_non_critical_push_gets_no_email_fallback(): void
    {
        Mail::fake();
        $this->interruptedCriticalPush(false);

        $this->artisan('monitoring:deliver-alerts')->assertSuccessful();

        Mail::assertNothingSent();
        $this->assertSame(0, MonitoringAlertDelivery::query()->where('channel', 'email')->count());
    }

    public function test_only_push_service_rejections_count_toward_device_removal(): void
    {
        $owner = $this->asOwner(['email_verified_at' => now()]);
        $this->postJson(route('owner.notifications.push-subscriptions.store'), $this->subscription())->assertCreated();
        config(['webpush.failures_before_removal' => 3]);

        // Our own outage, network, VAPID key or 5xx: never removes the device, however long it lasts.
        $this->sender->outcome = PushOutcome::Failed;
        for ($i = 0; $i < 6; $i++) {
            $this->postJson(route('owner.notifications.push-test'))->assertOk();
        }
        $device = OwnerPushSubscription::query()->where('user_id', $owner->id)->firstOrFail();
        $this->assertSame(0, $device->failure_count);

        $this->sender->outcome = PushOutcome::Rejected;
        $this->postJson(route('owner.notifications.push-test'))->assertOk();
        $this->postJson(route('owner.notifications.push-test'))->assertOk();
        $this->assertSame(2, $device->refresh()->failure_count);
        $this->postJson(route('owner.notifications.push-test'))->assertOk();
        $this->assertSame(0, OwnerPushSubscription::query()->count());
    }

    public function test_the_push_topic_is_a_keyed_hash_not_a_plain_hash_of_the_incident_id(): void
    {
        $this->asOwner(['email_verified_at' => now()]);
        $this->postJson(route('owner.notifications.push-subscriptions.store'), $this->subscription())->assertCreated();
        $topics = [];
        $this->app->instance(WebPushSender::class, new class($topics) implements WebPushSender
        {
            public function __construct(public array &$topics) {}

            public function send(OwnerPushSubscription $subscription, PushMessage $message): PushOutcome
            {
                $this->topics[] = $message->topic;

                return PushOutcome::Sent;
            }
        });

        app(MonitoringEngine::class)->record($this->observation());
        $this->artisan('monitoring:deliver-alerts')->assertSuccessful();

        $incidentId = (int) MonitoringIncident::query()->value('id');
        $this->assertCount(1, $topics);
        $this->assertSame(32, strlen($topics[0]));
        $this->assertNotSame(substr(hash('sha256', 'monitoring-incident:'.$incidentId), 0, 32), $topics[0]);
        $this->assertSame(substr(hash_hmac('sha256', 'monitoring-incident:'.$incidentId, (string) config('app.key')), 0, 32), $topics[0]);
    }

    public function test_the_device_limit_holds_and_a_repeated_registration_is_idempotent(): void
    {
        $this->asOwner();
        config(['webpush.max_subscriptions_per_user' => 2]);
        $this->postJson(route('owner.notifications.push-subscriptions.store'), $this->subscription('https://web.push.apple.com/1'))->assertCreated();
        $this->postJson(route('owner.notifications.push-subscriptions.store'), $this->subscription('https://web.push.apple.com/2'))->assertCreated();
        $this->postJson(route('owner.notifications.push-subscriptions.store'), $this->subscription('https://web.push.apple.com/3'))->assertStatus(422);
        $this->postJson(route('owner.notifications.push-subscriptions.store'), $this->subscription('https://web.push.apple.com/2'))->assertOk();
        $this->assertSame(2, OwnerPushSubscription::query()->count());
    }

    /** @return array{endpoint: string, p256dh: string, auth: string} */
    private function realSubscriptionKeys(): array
    {
        $key = @openssl_pkey_new(['curve_name' => 'prime256v1', 'private_key_type' => OPENSSL_KEYTYPE_EC]);
        if ($key === false) {
            $this->markTestSkipped('This PHP/OpenSSL build cannot create EC keys.');
        }
        $details = openssl_pkey_get_details($key);
        $point = "\x04".str_pad($details['ec']['x'], 32, "\0", STR_PAD_LEFT).str_pad($details['ec']['y'], 32, "\0", STR_PAD_LEFT);
        $b64 = fn (string $raw) => rtrim(strtr(base64_encode($raw), '+/', '-_'), '=');

        return ['endpoint' => self::ENDPOINT, 'p256dh' => $b64($point), 'auth' => $b64(random_bytes(16))];
    }

    public function test_the_real_sender_never_follows_redirects_and_maps_status_codes(): void
    {
        $keys = $this->realSubscriptionKeys();
        $vapid = @openssl_pkey_new(['curve_name' => 'prime256v1', 'private_key_type' => OPENSSL_KEYTYPE_EC]);
        $d = openssl_pkey_get_details($vapid);
        $b64 = fn (string $raw) => rtrim(strtr(base64_encode($raw), '+/', '-_'), '=');
        config(['webpush.enabled' => true, 'webpush.vapid' => [
            'public_key' => $b64("\x04".str_pad($d['ec']['x'], 32, "\0", STR_PAD_LEFT).str_pad($d['ec']['y'], 32, "\0", STR_PAD_LEFT)),
            'private_key' => $b64(str_pad($d['ec']['d'], 32, "\0", STR_PAD_LEFT)),
            'subject' => 'mailto:ops@example.test',
        ]]);
        $subscription = (new OwnerPushSubscription)->forceFill(['endpoint' => $keys['endpoint'], 'public_key' => $keys['p256dh'], 'auth_token' => $keys['auth']]);
        $message = new PushMessage('t', 'b', '/owner/notifications/alerts');

        $run = function (array $responses) use ($subscription, $message): array {
            $history = [];
            $stack = HandlerStack::create(new MockHandler($responses));
            $stack->push(Middleware::history($history));
            $client = new Client(['handler' => $stack] + MinishlinkWebPushSender::HTTP_OPTIONS);

            return [(new MinishlinkWebPushSender($client))->send($subscription, $message), count($history)];
        };
        $R = Response::class;

        [$outcome, $requests] = $run([new $R(302, ['Location' => 'https://evil.example/x']), new $R(201)]);
        $this->assertSame(PushOutcome::Failed, $outcome);
        $this->assertSame(1, $requests, 'the redirect target is never requested');
        $this->assertSame(PushOutcome::Sent, $run([new $R(201)])[0]);
        $this->assertSame(PushOutcome::Gone, $run([new $R(410)])[0]);
        $this->assertSame(PushOutcome::Gone, $run([new $R(404)])[0]);
        $this->assertSame(PushOutcome::Rejected, $run([new $R(400)])[0]);
        foreach ([401, 403, 429, 500, 503] as $status) {
            $this->assertSame(PushOutcome::Failed, $run([new $R($status)])[0], (string) $status);
        }
    }

    public function test_a_later_escalation_does_not_resurrect_an_old_non_critical_push(): void
    {
        Mail::fake();
        $owner = $this->owner(['email_verified_at' => now()]);
        (new OwnerNotificationPreference)->forceFill(['user_id' => $owner->id, 'warning_email' => false, 'warning_push' => true, 'critical_email' => false, 'critical_push' => true, 'push_customized' => true])->save();
        (new OwnerPushSubscription)->forceFill([
            'user_id' => $owner->id, 'endpoint_hash' => OwnerPushSubscription::hashEndpoint(self::ENDPOINT),
            'endpoint' => self::ENDPOINT, 'public_key' => 'k', 'auth_token' => 'a',
        ])->save();
        $this->sender->outcome = PushOutcome::Failed; // 5xx / outage

        app(MonitoringEngine::class)->record($this->observation(MonitoringSeverity::Warning));
        $this->artisan('monitoring:deliver-alerts')->assertSuccessful();
        $warningPush = MonitoringAlertDelivery::query()->where('channel', 'push')->firstOrFail();
        $this->assertSame('failed', $warningPush->status);

        // Two hours later the same incident escalates to critical.
        $this->travel(2)->hours();
        app(MonitoringEngine::class)->record($this->observation(MonitoringSeverity::Critical));
        $this->artisan('monitoring:deliver-alerts')->assertSuccessful();
        $this->artisan('monitoring:deliver-alerts')->assertSuccessful();

        $emails = MonitoringAlertDelivery::query()->where('channel', 'email')->get();
        $this->assertCount(1, $emails, 'one e-mail for the critical transition only');
        $this->assertNotSame($warningPush->transition_id, $emails->first()->transition_id);
        $this->assertSame('critical', $emails->first()->transition->severity);
        Mail::assertSent(MonitoringIncidentMail::class, 1);
    }

    private function pushOnlyCriticalOwner(): void
    {
        $owner = $this->owner(['email_verified_at' => now()]);
        (new OwnerNotificationPreference)->forceFill(['user_id' => $owner->id, 'critical_email' => false, 'critical_push' => true, 'warning_email' => false, 'warning_push' => true, 'info_email' => false, 'info_push' => true, 'push_customized' => true])->save();
        (new OwnerPushSubscription)->forceFill([
            'user_id' => $owner->id, 'endpoint_hash' => OwnerPushSubscription::hashEndpoint(self::ENDPOINT),
            'endpoint' => self::ENDPOINT, 'public_key' => 'k', 'auth_token' => 'a',
        ])->save();
        $this->sender->outcome = PushOutcome::Failed;
    }

    public function test_a_repeated_escalation_with_a_weaker_sample_stays_critical_and_gets_its_fallback(): void
    {
        Mail::fake();
        $this->pushOnlyCriticalOwner();
        app(MonitoringEngine::class)->record($this->observation(MonitoringSeverity::Critical));
        $this->artisan('monitoring:deliver-alerts')->assertSuccessful();
        $this->travel(31)->minutes();
        // Repeated escalation whose own sample is only a warning: the incident is still critical.
        app(MonitoringEngine::class)->record($this->observation(MonitoringSeverity::Warning));
        $this->artisan('monitoring:deliver-alerts')->assertSuccessful();
        $this->artisan('monitoring:deliver-alerts')->assertSuccessful();

        $transitions = MonitoringTransition::query()->orderBy('id')->get();
        $this->assertSame(['critical', 'warning'], $transitions->pluck('severity')->all());
        $this->assertSame(2, MonitoringAlertDelivery::query()->where('channel', 'email')->count(), 'each critical alert has exactly one e-mail');
        Mail::assertSent(MonitoringIncidentMail::class, 2);
    }

    public function test_a_critical_incident_resolving_with_an_info_sample_still_gets_its_fallback(): void
    {
        Mail::fake();
        $this->pushOnlyCriticalOwner();
        app(MonitoringEngine::class)->record($this->observation(MonitoringSeverity::Critical));
        app(MonitoringEngine::class)->record(new MonitoringObservation(
            'platform.security-feed', MonitoringScope::Platform, 'platform', 'vulnerability-feed',
            HealthStatus::Healthy, MonitoringSeverity::Info, MonitoringReason::MONITORING_OK, 'vulnerability_source', ['available' => true], now(), 86400, 1, 1,
        ));
        $this->assertSame('resolved', MonitoringTransition::query()->latest('id')->value('event_type'));
        $this->artisan('monitoring:deliver-alerts')->assertSuccessful();
        $this->artisan('monitoring:deliver-alerts')->assertSuccessful();

        $this->assertSame(2, MonitoringAlertDelivery::query()->where('channel', 'email')->count());
        Mail::assertSent(MonitoringIncidentMail::class, 2);
    }

    public function test_device_keys_must_have_the_exact_web_push_shape(): void
    {
        $this->asOwner();
        $b64 = fn (string $raw) => rtrim(strtr(base64_encode($raw), '+/', '-_'), '=');
        foreach ([
            ['p256dh' => 'short', 'auth' => self::AUTH],
            ['p256dh' => self::P256DH, 'auth' => 'short'],
            ['p256dh' => $b64("\x03".str_repeat("\2", 64)), 'auth' => self::AUTH], // not an uncompressed point
            ['p256dh' => $b64("\x04".str_repeat("\2", 63)), 'auth' => self::AUTH],
            ['p256dh' => self::P256DH, 'auth' => $b64(str_repeat("\3", 17))],
            ['p256dh' => 'not base64url!!', 'auth' => self::AUTH],
        ] as $keys) {
            $this->postJson(route('owner.notifications.push-subscriptions.store'), ['endpoint' => self::ENDPOINT, 'keys' => $keys])->assertStatus(422);
        }
        $this->assertSame(0, OwnerPushSubscription::query()->count());
        $this->postJson(route('owner.notifications.push-subscriptions.store'), $this->subscription())->assertCreated();
    }

    public function test_the_removal_threshold_has_one_default(): void
    {
        $this->assertSame(10, config('webpush.failures_before_removal'));
        config(['webpush' => Arr::except(config('webpush'), 'failures_before_removal')]); // the code default must agree
        $owner = $this->asOwner();
        $this->postJson(route('owner.notifications.push-subscriptions.store'), $this->subscription())->assertCreated();
        $this->sender->outcome = PushOutcome::Rejected;
        for ($i = 0; $i < 9; $i++) {
            $this->postJson(route('owner.notifications.push-test'))->assertOk();
        }
        $this->assertSame(1, OwnerPushSubscription::query()->where('user_id', $owner->id)->count());
        $this->postJson(route('owner.notifications.push-test'))->assertOk();
        $this->assertSame(0, OwnerPushSubscription::query()->count());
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
