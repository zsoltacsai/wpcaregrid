<?php

namespace App\Jobs;

use App\Billing\SubscriptionStatus;
use App\Mail\BillingLifecycleNotice;
use App\Mail\OrderConfirmation;
use App\Mail\OwnerPaymentReceived;
use App\Mail\PaymentConfirmation;
use App\Mail\PaymentFailed;
use App\Mail\SubscriptionActivated;
use App\Mail\SubscriptionCanceled;
use App\Models\BillingEmailOutbox;
use App\Models\Subscription;
use App\Models\User;
use Illuminate\Bus\Queueable;
use Illuminate\Contracts\Queue\ShouldBeUnique;
use Illuminate\Contracts\Queue\ShouldQueue;
use Illuminate\Foundation\Bus\Dispatchable;
use Illuminate\Queue\InteractsWithQueue;
use Illuminate\Queue\SerializesModels;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Facades\Mail;
use Symfony\Component\Mailer\Exception\TransportExceptionInterface;
use Throwable;

/** Sends one outbox record once; ambiguous delivery outcomes are never blindly retried. */
class ProcessBillingEmailOutboxJob implements ShouldBeUnique, ShouldQueue
{
    use Dispatchable, InteractsWithQueue, Queueable, SerializesModels;

    public int $tries = 1;

    public int $timeout = 120;

    public int $uniqueFor = 900;

    public function __construct(public readonly int $outboxId) {}

    public function uniqueId(): string
    {
        return (string) $this->outboxId;
    }

    public function handle(): void
    {
        $claimed = DB::transaction(function (): ?BillingEmailOutbox {
            $row = BillingEmailOutbox::query()->whereKey($this->outboxId)->first();
            if (! $row) {
                return null;
            }

            // Keep the lock order consistent with the Stripe webhook path:
            // subscription first, then outbox. A stale grace-expiry notice
            // must not be sent after payment recovery or another state change.
            $subscription = null;
            if ($row->notification === 'billing_action_required') {
                $subscription = $row->subscription_id
                    ? Subscription::query()->whereKey($row->subscription_id)->lockForUpdate()->first()
                    : null;
            }

            $row = BillingEmailOutbox::query()->whereKey($this->outboxId)->lockForUpdate()->first();
            if (! $row || $row->status !== 'pending' || $row->next_attempt_at?->isFuture()) {
                return null;
            }

            if ($row->notification === 'billing_action_required'
                && (! $subscription
                    || $subscription->status !== SubscriptionStatus::PastDue
                    || ! $subscription->grace_expired_at
                    || ! $subscription->grace_started_at
                    || $subscription->last_payment_status === 'paid')) {
                $row->forceFill([
                    'status' => 'cancelled',
                    'updated_at' => now(),
                ])->save();

                return null;
            }

            // A late Stripe event of a closed account: there is no customer address left. The Owner's own notice still goes.
            if ($row->notification !== 'owner_payment_received' && $row->customer?->isAnonymized()) {
                $row->forceFill(['status' => 'cancelled', 'updated_at' => now()])->save();

                return null;
            }

            $row->forceFill([
                'status' => 'processing',
                'attempts' => $row->attempts + 1,
                'lease_expires_at' => now()->addMinutes(15),
            ])->save();

            return $row;
        }, attempts: 3);

        if (! $claimed) {
            return;
        }

        $originalLocale = app()->getLocale();
        try {
            app()->setLocale($claimed->locale);
            $row = $claimed->load(['customer.user', 'subscription.customer', 'billingInvoice']);
            $customer = $row->customer;
            $subscription = $row->subscription;
            if (! $customer) {
                throw new \RuntimeException('Billing email recipient is unavailable.');
            }

            $recipients = $row->notification === 'owner_payment_received' ? $this->ownerRecipients() : $customer->email;
            $mailable = match ($row->notification) {
                'subscription_activated' => $subscription ? new SubscriptionActivated($subscription) : throw new \RuntimeException('Billing email subscription is unavailable.'),
                'order_confirmation' => $subscription?->checkoutIntent ? new OrderConfirmation($subscription->checkoutIntent, $subscription->activated_at) : throw new \RuntimeException('Order details are unavailable.'),
                'payment_received' => ($subscription && $row->billingInvoice?->money('amount_paid'))
                    ? new PaymentConfirmation($subscription, $row->billingInvoice->money('amount_paid'))
                    : throw new \RuntimeException('Paid invoice details are unavailable.'),
                'owner_payment_received' => ($subscription && $row->billingInvoice?->money('amount_paid'))
                    ? new OwnerPaymentReceived($subscription, $row->billingInvoice)
                    : throw new \RuntimeException('Paid invoice details are unavailable.'),
                'payment_failed' => ($subscription && $row->billingInvoice?->money('amount_due'))
                    ? new PaymentFailed($subscription, $row->billingInvoice->money('amount_due'))
                    : throw new \RuntimeException('Failed invoice details are unavailable.'),
                'subscription_canceled' => $subscription ? new SubscriptionCanceled($subscription) : throw new \RuntimeException('Billing email subscription is unavailable.'),
                default => new BillingLifecycleNotice(
                    $customer,
                    $row->notification,
                    data_get($row->payload, 'plan_name') ?: $subscription?->planName(),
                    data_get($row->payload, 'interval'),
                ),
            };
            // Delivered now, inside this claimed attempt: several of these mailables implement ShouldQueue, and send() would
            // only push them to the queue, so the row below would say 'sent' while the real delivery could still fail unseen.
            Mail::to($recipients)->sendNow($mailable);
            BillingEmailOutbox::query()->whereKey($row->id)->where('status', 'processing')->update([
                'status' => 'sent',
                'sent_at' => now(),
                'lease_expires_at' => null,
                'failure_category' => null,
                'next_attempt_at' => null,
                'updated_at' => now(),
            ]);
        } catch (Throwable $exception) {
            $transientConnectFailure = $this->isPreDeliveryConnectionFailure($exception);
            $authFailure = $this->isAuthenticationFailure($exception);
            $retry = $transientConnectFailure && $claimed->attempts < 3;
            BillingEmailOutbox::query()->whereKey($claimed->id)->where('status', 'processing')->update([
                'status' => $retry ? 'pending' : ($transientConnectFailure || $authFailure ? 'failed' : 'delivery_unknown'),
                'failure_category' => $retry ? 'transient_connectivity' : ($authFailure ? 'provider_authentication' : ($transientConnectFailure ? 'connectivity_retry_exhausted' : mb_substr(class_basename($exception), 0, 80))),
                'lease_expires_at' => null,
                'next_attempt_at' => $retry ? now()->addMinutes(min(15, 2 ** $claimed->attempts)) : null,
                'updated_at' => now(),
            ]);
            Log::warning('Billing lifecycle email delivery outcome requires review.', [
                'outbox_id' => $claimed->id,
                'notification' => $claimed->notification,
                'category' => class_basename($exception),
            ]);
        } finally {
            app()->setLocale($originalLocale);
        }
    }

    /** @return list<string> verified Owner logins, in one message */
    private function ownerRecipients(): array
    {
        $owners = User::query()->where('role', User::ROLE_OWNER)->whereNotNull('email_verified_at')
            ->whereDoesntHave('customer')->orderBy('id')->pluck('email')->all();

        return $owners !== [] ? $owners : throw new \RuntimeException('No verified Owner login can receive the payment notice.');
    }

    private function isPreDeliveryConnectionFailure(Throwable $exception): bool
    {
        if (! $exception instanceof TransportExceptionInterface) {
            return false;
        }

        return preg_match('/connection refused|connection timed out|failed to connect|could not connect|network is unreachable|temporary failure in name resolution/i', $exception->getMessage()) === 1;
    }

    private function isAuthenticationFailure(Throwable $exception): bool
    {
        if (! $exception instanceof TransportExceptionInterface) {
            return false;
        }

        return preg_match('/authentication failed|could not authenticate|invalid credentials|username and password not accepted/i', $exception->getMessage()) === 1;
    }
}
