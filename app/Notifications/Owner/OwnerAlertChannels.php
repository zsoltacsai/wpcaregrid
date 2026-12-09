<?php

namespace App\Notifications\Owner;

use App\Models\OwnerNotificationPreference;
use App\Models\OwnerPushSubscription;
use App\Models\User;
use App\Monitoring\MonitoringSeverity;

/**
 * The single place that decides where an Owner alert goes (docs/OWNER_NOTIFICATIONS.md).
 * Preferences are per login and per severity. Rules that cannot be configured away:
 *  - a critical alert always has a channel: if e-mail is off and push cannot be delivered
 *    (no device, or Web Push not configured), e-mail is used anyway;
 *  - the settings reject switching both channels off for critical.
 */
final class OwnerAlertChannels
{
    public const DEFAULT_EMAIL = true;

    public const DEFAULT_PUSH = false;

    public function enabled(): bool
    {
        return (bool) config('webpush.enabled');
    }

    public function preference(User $user): OwnerNotificationPreference
    {
        return OwnerNotificationPreference::query()->where('user_id', $user->id)->first()
            ?? new OwnerNotificationPreference([
                'critical_email' => self::DEFAULT_EMAIL, 'critical_push' => self::DEFAULT_PUSH,
                'warning_email' => self::DEFAULT_EMAIL, 'warning_push' => self::DEFAULT_PUSH,
                'info_email' => self::DEFAULT_EMAIL, 'info_push' => self::DEFAULT_PUSH,
                'push_customized' => false,
            ]);
    }

    public function hasDevice(User $user): bool
    {
        return $this->enabled() && OwnerPushSubscription::query()->where('user_id', $user->id)->exists();
    }

    /** @return array{email: bool, push: bool} */
    public function forSeverity(User $user, MonitoringSeverity $severity): array
    {
        $preference = $this->preference($user);
        $email = (bool) $preference->{$severity->value.'_email'};
        $push = (bool) $preference->{$severity->value.'_push'} && $this->hasDevice($user);

        if ($severity === MonitoringSeverity::Critical && ! $email && ! $push) {
            $email = true;
        }

        return ['email' => $email, 'push' => $push];
    }

    /**
     * Severities with no channel that would reach the Owner, for the settings UI to warn about.
     *
     * @return list<string>
     */
    public function unreachableSeverities(User $user): array
    {
        $preference = $this->preference($user);
        $device = $this->hasDevice($user);
        $out = [];
        foreach (OwnerNotificationPreference::SEVERITIES as $severity) {
            if (! $preference->{$severity.'_email'} && ! ($preference->{$severity.'_push'} && $device)) {
                $out[] = $severity;
            }
        }

        return $out;
    }
}
