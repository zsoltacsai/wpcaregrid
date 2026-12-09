<?php

namespace App\Http\Controllers\Owner;

use App\Http\Controllers\Controller;
use App\Models\OwnerNotificationPreference;
use App\Models\OwnerPushSubscription;
use App\Models\User;
use App\Notifications\Owner\OwnerAlertChannels;
use App\Notifications\Owner\OwnerPushService;
use App\Notifications\Owner\Push\PushMessage;
use App\Owner\AdminAudit;
use Illuminate\Database\UniqueConstraintViolationException;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Illuminate\Validation\ValidationException;

/**
 * The signed-in Owner's own notification settings and push devices (docs/OWNER_NOTIFICATIONS.md).
 * Everything is scoped to the authenticated login; no request can name another user.
 */
final class NotificationSettingsController extends Controller
{
    public function show(Request $request, OwnerAlertChannels $channels): JsonResponse
    {
        return response()->json($this->state($request, $channels));
    }

    public function update(Request $request, OwnerAlertChannels $channels): JsonResponse
    {
        $rules = [];
        foreach (OwnerNotificationPreference::SEVERITIES as $severity) {
            $rules[$severity.'_email'] = ['required', 'boolean'];
            $rules[$severity.'_push'] = ['required', 'boolean'];
        }
        $data = $request->validate($rules);

        if (! $data['critical_email'] && ! $data['critical_push']) {
            throw ValidationException::withMessages(['critical_email' => __('owner_notifications.critical_needs_channel')]);
        }

        $user = $request->user('owner');
        $this->savePreference($user, $data + ['push_customized' => true]);

        AdminAudit::record($user, 'owner_notifications.preferences_updated', 'user', (string) $user->id, array_map('intval', $data));

        return response()->json($this->state($request, $channels));
    }

    public function storeSubscription(Request $request, OwnerAlertChannels $channels): JsonResponse
    {
        abort_unless($channels->enabled(), 409, __('owner_notifications.push_not_configured'));

        $data = $request->validate([
            'endpoint' => ['required', 'string', 'max:2048', 'url:https', function (string $attribute, mixed $value, \Closure $fail): void {
                if (! $this->endpointAllowed((string) $value)) {
                    $fail(__('owner_notifications.endpoint_not_allowed'));
                }
            }],
            'keys' => ['required', 'array'],
            'keys.p256dh' => ['required', 'string', 'max:255', $this->keyRule(65, "\x04")],
            'keys.auth' => ['required', 'string', 'max:255', $this->keyRule(16)],
            'device_name' => ['nullable', 'string', 'max:80'],
        ]);

        $user = $request->user('owner');
        $hash = OwnerPushSubscription::hashEndpoint($data['endpoint']);

        // One transaction per login (row lock) so parallel requests can neither exceed the device limit
        // nor collide on the unique (user, endpoint) index; a lost race is retried once.
        $attempt = function () use ($user, $hash, $data) {
            return DB::transaction(function () use ($user, $hash, $data) {
                User::query()->whereKey($user->id)->lockForUpdate()->first();
                $existing = OwnerPushSubscription::query()->where('user_id', $user->id)->where('endpoint_hash', $hash)->first();
                if (! $existing && OwnerPushSubscription::query()->where('user_id', $user->id)->count() >= (int) config('webpush.max_subscriptions_per_user', 10)) {
                    throw ValidationException::withMessages(['endpoint' => __('owner_notifications.too_many_devices')]);
                }
                $subscription = $existing ?? new OwnerPushSubscription;
                $subscription->forceFill([
                    'user_id' => $user->id,
                    'endpoint_hash' => $hash,
                    'endpoint' => $data['endpoint'],
                    'public_key' => $data['keys']['p256dh'],
                    'auth_token' => $data['keys']['auth'],
                    'device_name' => isset($data['device_name']) ? trim(strip_tags($data['device_name'])) ?: null : $subscription->device_name,
                    'failure_count' => 0,
                ])->save();

                return [$subscription, $existing !== null];
            });
        };
        try {
            [$subscription, $existed] = $attempt();
        } catch (UniqueConstraintViolationException) {
            [$subscription, $existed] = $attempt();
        }

        // The first device turns push on once; after that the Owner's own choices apply.
        if (! $channels->preference($user)->push_customized) {
            $this->savePreference($user, ['critical_push' => true, 'warning_push' => true, 'info_push' => true, 'push_customized' => true]);
        }

        AdminAudit::record($user, 'owner_notifications.push_device_added', 'push_subscription', (string) $subscription->id);

        return response()->json($this->state($request, $channels), $existed ? 200 : 201);
    }

    public function destroySubscription(Request $request, string $subscription, OwnerAlertChannels $channels): JsonResponse
    {
        abort_unless(ctype_digit($subscription), 404);
        $user = $request->user('owner');
        $row = OwnerPushSubscription::query()->where('user_id', $user->id)->findOrFail((int) $subscription);
        $row->delete();

        AdminAudit::record($user, 'owner_notifications.push_device_removed', 'push_subscription', (string) $subscription);

        return response()->json($this->state($request, $channels));
    }

    public function sendTest(Request $request, OwnerAlertChannels $channels, OwnerPushService $push): JsonResponse
    {
        abort_unless($channels->enabled(), 409, __('owner_notifications.push_not_configured'));

        $result = $push->sendToUser($request->user('owner'), new PushMessage(
            __('owner_notifications.test.title'),
            __('owner_notifications.test.body'),
            route('owner.notifications.alerts', [], false),
        ));

        return response()->json(['result' => $result] + $this->state($request, $channels));
    }

    /** @param  array<string, bool>  $values */
    private function savePreference(User $user, array $values): void
    {
        $save = fn () => OwnerNotificationPreference::forUser($user)->forceFill($values)->save();
        try {
            $save();
        } catch (UniqueConstraintViolationException) {
            // A parallel first save created the row meanwhile: apply on top of it.
            $save();
        }
    }

    /** base64url key of an exact byte length (p256dh: 65 bytes, uncompressed point; auth: 16 bytes). */
    private function keyRule(int $bytes, ?string $firstByte = null): \Closure
    {
        return function (string $attribute, mixed $value, \Closure $fail) use ($bytes, $firstByte): void {
            $raw = is_string($value) && preg_match('/^[A-Za-z0-9_\-]+={0,2}$/', $value) === 1
                ? base64_decode(strtr(rtrim($value, '='), '-_', '+/'), true) : false;
            if ($raw === false || strlen($raw) !== $bytes || ($firstByte !== null && $raw[0] !== $firstByte)) {
                $fail(__('owner_notifications.invalid_key'));
            }
        };
    }

    private function endpointAllowed(string $endpoint): bool
    {
        $parts = parse_url($endpoint);
        $host = strtolower((string) ($parts['host'] ?? ''));
        if (($parts['scheme'] ?? '') !== 'https' || $host === '' || isset($parts['user']) || isset($parts['pass'])
            || (isset($parts['port']) && (int) $parts['port'] !== 443) || filter_var($host, FILTER_VALIDATE_IP) !== false) {
            return false;
        }
        if (in_array($host, (array) config('webpush.allowed_endpoint_hosts', []), true)) {
            return true;
        }
        foreach ((array) config('webpush.allowed_endpoint_host_suffixes', []) as $suffix) {
            if ($host === $suffix || str_ends_with($host, '.'.$suffix)) {
                return true;
            }
        }

        return false;
    }

    /** @return array<string, mixed> */
    private function state(Request $request, OwnerAlertChannels $channels): array
    {
        $user = $request->user('owner');
        $preference = $channels->preference($user);
        $preferences = [];
        foreach (OwnerNotificationPreference::SEVERITIES as $severity) {
            $preferences[$severity] = ['email' => (bool) $preference->{$severity.'_email'}, 'push' => (bool) $preference->{$severity.'_push'}];
        }

        return [
            'preferences' => $preferences,
            'push' => [
                'configured' => $channels->enabled(),
                // The public key is public by design; the private key never leaves the server environment.
                'public_key' => $channels->enabled() ? config('webpush.vapid.public_key') : null,
            ],
            'devices' => OwnerPushSubscription::query()->where('user_id', $user->id)->orderBy('id')->get()
                ->map(fn (OwnerPushSubscription $s) => [
                    'id' => $s->id,
                    'device_name' => $s->device_name,
                    'last_success_at' => $s->last_success_at?->toIso8601String(),
                    'last_failure_at' => $s->last_failure_at?->toIso8601String(),
                ])->all(),
            'unreachable_severities' => $channels->unreachableSeverities($user),
            'critical_fallback' => 'email',
        ];
    }
}
