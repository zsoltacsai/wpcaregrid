<?php

namespace App\Privacy;

use App\Billing\SubscriptionStatus;
use App\Connector\DisconnectWebsite;
use App\Models\BillingReconciliationMarker;
use App\Models\CheckoutIntent;
use App\Models\Customer;
use App\Models\MonitoringIncident;
use App\Models\PrivacyRequestEvent;
use App\Offers\OfferStatus;
use App\Owner\AdminAudit;
use Carbon\CarbonInterface;
use Illuminate\Database\Eloquent\Builder;
use Illuminate\Support\Facades\DB;

/**
 * Closes and anonymises the account of a customer whose last contract ended 90 days ago (docs/DATA_RETENTION.md, "Accounts after the contract").
 *
 * Only the account goes: the profile, the login, the website addresses and the connector credentials. The order, the accepted texts, the billing
 * identity, payments and maintenance records are evidence with their own time and are never touched here. No state is stored: the due date
 * comes from the subscriptions, so after a restore of the platform database the next daily run repeats the closing by itself.
 */
final class AccountClosing
{
    /** The privacy notice: 90 days, then at most 14 days for the anonymisation. */
    public const DAYS = 90;

    /** An order this young may still turn into a contract. Shorter than the 14 days of the notice. */
    private const RECENT_ORDER_DAYS = 10;

    public function __construct(private readonly PrivacyProfileAnonymizer $anonymizer, private readonly DisconnectWebsite $disconnect) {}

    /** Default off; only an exact boolean true (StrictBool) enables. Platform recovery mode always stops it. */
    public function enabled(): bool
    {
        return config('privacy.account_closing.enabled') === true && ! config('platform.recovery_mode');
    }

    /**
     * Customers whose every contract ended long enough ago, the longest ended first. Someone who never had a subscription is not covered.
     *
     * @return Builder<Customer>
     */
    public function due(?CarbonInterface $now = null): Builder
    {
        $cutoff = ($now ?? now())->copy()->subDays(self::DAYS);

        return $this->ended()
            ->whereDoesntHave('subscriptions', fn (Builder $query) => $query->whereNull('ended_at')->orWhere('ended_at', '>', $cutoff))
            ->whereDoesntHave('recoveryOffers', fn (Builder $query) => $query->where('paid_at', '>', $cutoff)->orWhere('completed_at', '>', $cutoff))
            ->withMax('subscriptions', 'ended_at')->orderBy('subscriptions_max_ended_at')->orderBy('id');
    }

    /** Why a due account must wait, as a fixed code; null when it can be closed now. */
    public function blocker(Customer $customer): ?string
    {
        return match (true) {
            // A staff login must never be overwritten.
            $customer->user !== null && $customer->user->role !== null => 'staff_login',
            // A request for a copy or a correction is answered first. Closure and erasure requests ask for exactly this.
            $customer->privacyRequests()->where('active_request_key', 'active')
                ->whereNotIn('request_type', [PrivacyRequestType::AccountClosure, PrivacyRequestType::Erasure])->exists() => 'privacy_request_open',
            // A draft and a paid offer have no automatic end: the Owner completes or cancels them.
            $customer->recoveryOffers()->whereIn('status', [OfferStatus::Draft, OfferStatus::Offered, OfferStatus::Accepted, OfferStatus::Paid])->exists() => 'offer_open',
            // Until Stripe closes it or the Owner settles it. One without a known customer may be anybody's.
            BillingReconciliationMarker::query()->where('kind', BillingReconciliationMarker::KIND_DISPUTE)
                ->where('status', '<>', BillingReconciliationMarker::STATUS_RESOLVED)
                ->whereNotIn('external_status', BillingReconciliationMarker::DISPUTE_CLOSED_STATUSES)
                ->where(fn (Builder $query) => $query->where('customer_id', $customer->id)->orWhereNull('customer_id'))->exists() => 'dispute_open',
            // Stored customer data goes first (backup:delete-after-service-end); a hold or a longer Owner time keeps the account too.
            $customer->websites()->whereHas('backups', fn (Builder $query) => $query->whereNotNull('storage_provider')->whereNull('objects_deleted_at'))->exists() => 'backups_stored',
            $customer->billingEmailOutbox()->whereIn('status', ['pending', 'processing'])->exists() => 'mail_waiting',
            CheckoutIntent::query()->where('created_at', '>', now()->subDays(self::RECENT_ORDER_DAYS))
                ->where(fn (Builder $query) => $query->where('customer_id', $customer->id)->orWhere('email', $customer->email))->exists() => 'recent_order',
            // A new contract whose Stripe notification failed is not visible yet, and notifications do not always name their customer.
            DB::table('stripe_webhook_inbox')->where('status', '<>', 'processed')->exists() => 'stripe_notification_unsettled',
            default => null,
        };
    }

    /** False when the account may not be closed (any more); everything is checked again under the lock. */
    public function close(Customer $customer): bool
    {
        return $this->enabled() && DB::transaction(function () use ($customer): bool {
            $locked = Customer::query()->whereKey($customer->id)->lockForUpdate()->first();
            if ($locked === null || ! $this->due()->whereKey($locked->id)->exists() || $this->blocker($locked) !== null) {
                return false;
            }

            $websites = $locked->websites()->get();
            foreach ($websites as $website) {
                ($this->disconnect)($website, 'account_closed', 'system');
                $address = 'https://'.$website->uuid.'.'.NonDeliverableIdentity::DOMAIN;
                $website->connectors()->update(['site_url' => $address, 'admin_access_url' => null]);
                $website->forceFill(['url' => $address])->save();
            }
            // The site is not monitored any more, so nothing else would ever settle these.
            MonitoringIncident::query()->where('subject_type', 'website')->whereIn('subject_id', $websites->pluck('uuid'))->where('status', 'open')
                ->update(['status' => 'resolved', 'resolved_at' => now(), 'resolution_reason' => 'website.account_closed']);
            $this->anonymizer->apply($locked);
            $this->completeClosureRequests($locked);
            AdminAudit::record(null, 'privacy.account.closed', 'customer', $locked->uuid, ['days_after_contract' => self::DAYS]);

            return true;
        }, attempts: 3);
    }

    /** The request asked for exactly this; left open it would still offer to restore the access. */
    private function completeClosureRequests(Customer $customer): void
    {
        $requests = $customer->privacyRequests()->where('request_type', PrivacyRequestType::AccountClosure)->where('active_request_key', 'active')->lockForUpdate()->get();
        foreach ($requests as $request) {
            $from = $request->status;
            $request->forceFill(['status' => PrivacyRequestStatus::Completed, 'active_request_key' => null, 'lock_version' => $request->lock_version + 1])->save();
            PrivacyRequestEvent::create(['privacy_request_id' => $request->id, 'event_type' => 'status_changed', 'from_status' => $from->value,
                'to_status' => PrivacyRequestStatus::Completed->value, 'metadata' => ['reason_code' => 'account_closed']]);
        }
    }

    /** Accounts still open two days after they were due, and ended ones without an end date to count from. */
    public function overdue(): int
    {
        return $this->due(now()->subDays(2))->count()
            + $this->ended()->whereHas('subscriptions', fn (Builder $query) => $query->whereNull('ended_at'))->count();
    }

    /** @return Builder<Customer> not anonymised, had a subscription, none of them runs */
    private function ended(): Builder
    {
        $ended = array_filter(SubscriptionStatus::cases(), fn (SubscriptionStatus $status) => $status->hasEnded());

        return Customer::query()
            ->whereNot(fn (Builder $query) => $query->anonymized())
            ->whereHas('subscriptions')
            ->whereDoesntHave('subscriptions', fn (Builder $query) => $query->whereNotIn('status', $ended))
            ->whereDoesntHave('syntheticFixture');
    }
}
