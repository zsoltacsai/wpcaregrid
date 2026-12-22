<?php

namespace App\Websites;

use App\Billing\SubscriptionStatus;
use App\Models\Subscription;
use App\Models\Website;
use App\Owner\AdminAudit;
use App\Pricing\ProductType;
use Illuminate\Database\Eloquent\Builder;
use Illuminate\Database\UniqueConstraintViolationException;

/**
 * A returning customer: their website, whose own subscription has ended, moves to the new subscription and keeps its
 * backups, history and connector. A website that still has a running (or merely unpaid) subscription never moves.
 */
final class ReattachWebsite
{
    /**
     * Every website except one whose own subscription has ended; only these make a URL "already added".
     *
     * @param  \Illuminate\Contracts\Database\Query\Builder  $query
     */
    public static function whereOccupied($query): void
    {
        $query->whereNotExists(fn ($subscriptions) => $subscriptions->selectRaw('1')->from('subscriptions')
            ->whereColumn('subscriptions.id', 'websites.subscription_id')->whereIn('subscriptions.status', self::ended()));
    }

    /** Call inside a transaction, with the new subscription locked and granting access. False when the website must stay where it is. */
    public function attempt(Website $website, Subscription $subscription, ProductType $type): bool
    {
        $moved = Website::query()->whereKey($website->id)
            ->where('customer_id', $subscription->customer_id)
            ->whereHas('subscription', fn (Builder $current) => $current->whereIn('status', self::ended()))
            ->lockForUpdate()->first();
        if ($moved === null) {
            return false;
        }

        $previous = $moved->subscription?->uuid;
        try {
            $moved->forceFill(['subscription_id' => $subscription->id, 'type' => $type])->save();
        } catch (UniqueConstraintViolationException) {
            // Another website has just taken the new subscription.
            return false;
        }
        AdminAudit::record(null, 'website.subscription_reattached', 'subscription', $subscription->uuid, ['website' => $moved->uuid, 'previous' => $previous]);

        return true;
    }

    /** @return list<string> */
    private static function ended(): array
    {
        return array_values(array_map(fn ($status) => $status->value, array_filter(SubscriptionStatus::cases(), fn ($status) => $status->hasEnded())));
    }
}
