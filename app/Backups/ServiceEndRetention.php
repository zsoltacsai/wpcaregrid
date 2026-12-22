<?php

namespace App\Backups;

use App\Billing\SubscriptionStatus;
use App\Models\Backup;
use App\Models\PrivacyRetentionPolicy;
use App\Models\Subscription;
use App\Privacy\RetentionPolicyDefaults;
use Carbon\CarbonInterface;
use Illuminate\Database\Eloquent\Builder;
use Illuminate\Support\Facades\DB;

/**
 * When the backups of an ended service must go (docs/BACKUP_ENGINE.md, "Deletion after the service ends").
 *
 * The terms promise that backups stay available for a fixed time after the contract ends and are then deleted. The time
 * is never shorter than the RET-04 default (30 days); an active RET-04 policy or the Owner's per-subscription
 * "post-service days" can only make it longer. Only a subscription that has really ended counts: past due, unpaid and
 * paused ones do not, and neither does one without a recorded end date.
 */
final class ServiceEndRetention
{
    private const POLICY = 'RET-04';

    /** The Owner form's own bound; a larger stored value is not believed (date arithmetic would overflow into the past). */
    private const MAX_DAYS = 36500;

    /** Backups that may still hold data in storage; one in progress is first finished or failed by backup:monitor. */
    private const STORED = [BackupStatus::Verified, BackupStatus::Corrupt, BackupStatus::Failed];

    /** Default off; only an exact boolean true (StrictBool) enables. Platform recovery mode always stops it. */
    public function enabled(): bool
    {
        return config('backup.service_end_deletion.enabled') === true && ! config('platform.recovery_mode');
    }

    /** The shortest time any subscription's backups are kept; null when the active policy cannot be read (then nothing is due). */
    public function minimumDays(): ?int
    {
        $default = $this->days(RetentionPolicyDefaults::all()[self::POLICY]['value']);
        $policy = PrivacyRetentionPolicy::query()->where('policy_key', self::POLICY)->where('enabled', true)->orderByDesc('version')
            // Inside the deletion's transaction the value must be current, not from an older snapshot.
            ->when(DB::transactionLevel() > 0, fn (Builder $query) => $query->sharedLock())->first();
        $active = $policy === null ? $default : $this->days($policy->technical_value);

        return $default === null || $active === null ? null : max($default, $active);
    }

    /** The end of the promised retention time, or null when there is none to count from. */
    public function dueAt(Subscription $subscription): ?CarbonInterface
    {
        $minimum = $this->minimumDays();
        if ($minimum === null || ! $subscription->status?->hasEnded() || $subscription->ended_at === null) {
            return null;
        }

        return $subscription->ended_at->copy()->addDays(max($minimum, (int) $subscription->backupOwnerPolicy?->desired_post_service_days));
    }

    public function isDue(Subscription $subscription, ?CarbonInterface $now = null): bool
    {
        return $this->dueAt($subscription)?->lte($now ?? now()) === true && ! $this->customerCameBack($subscription);
    }

    /**
     * The customer has a running subscription that no website uses yet: it may be meant for this website, so its backups stay
     * until that is settled. Owner Admin → System reports it as overdue.
     */
    private function customerCameBack(Subscription $subscription): bool
    {
        return $subscription->customer_id !== null && Subscription::query()->where('customer_id', $subscription->customer_id)
            ->whereNotIn('status', $this->ended())->whereDoesntHave('website')->exists();
    }

    /** @return list<SubscriptionStatus> */
    private function ended(): array
    {
        return array_values(array_filter(SubscriptionStatus::cases(), fn (SubscriptionStatus $status) => $status->hasEnded()));
    }

    /**
     * Ended subscriptions whose website still has stored backups, oldest end first.
     *
     * @return Builder<Subscription>
     */
    public function endedWithStoredBackups(): Builder
    {
        return Subscription::query()
            ->whereIn('status', $this->ended())
            ->whereHas('website.backups', fn (Builder $query) => $this->stored($query))
            ->with(['website', 'backupOwnerPolicy'])
            ->orderBy('ended_at')->orderBy('id');
    }

    /**
     * Backups that may be deleted once due. A held backup (legal hold, incident) is left out: it waits for its release.
     *
     * @param  Builder<Backup>  $query
     * @return Builder<Backup>
     */
    public function stored(Builder $query): Builder
    {
        return $query->whereIn('status', self::STORED)
            ->whereNotNull('storage_provider')
            ->whereNull('objects_deleted_at')
            ->whereDoesntHave('protectionHolds', fn (Builder $holds) => $holds->whereNull('released_at'));
    }

    /** Backups kept only by an active hold although their subscription has ended. */
    public function held(): int
    {
        return Backup::query()->whereIn('status', self::STORED)->whereNull('objects_deleted_at')
            ->whereHas('protectionHolds', fn (Builder $holds) => $holds->whereNull('released_at'))
            ->whereHas('website.subscription', fn (Builder $query) => $query->whereIn('status', $this->ended()))->count();
    }

    /** Ended subscriptions still storing backups this many days after they were due, or without an end date to count from. */
    public function overdue(int $graceDays = 2): int
    {
        return $this->endedWithStoredBackups()->get()
            ->filter(fn (Subscription $subscription) => $subscription->ended_at === null || $this->dueAt($subscription)?->lte(now()->subDays($graceDays)) === true)
            ->count();
    }

    private function days(mixed $value): ?int
    {
        return is_array($value) && is_int($value['value'] ?? null) && $value['value'] >= 0 && $value['value'] <= self::MAX_DAYS && ($value['unit'] ?? null) === 'days'
            ? $value['value'] : null;
    }
}
