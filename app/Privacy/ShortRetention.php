<?php

namespace App\Privacy;

use Carbon\CarbonInterface;
use Closure;
use Illuminate\Database\Query\Builder;
use Illuminate\Support\Facades\DB;

/**
 * Technical data the privacy notice promises to keep only for a short time (docs/DATA_RETENTION.md).
 *
 * An event or e-mail still waiting for processing stays, whatever its age. Orders that were never paid go too, whatever their status. The Stripe event ids stay in
 * stripe_events, so a repeated event is still recognised. The row of a contract confirmation stays: it proves that it was sent.
 */
final class ShortRetention
{
    private const CHUNK = 500;

    /** An order that was never paid. A Stripe checkout session itself lives for a day. */
    private const UNPAID_ORDER_DAYS = 90;

    private const FINISHED_MAILS = ['sent', 'cancelled', 'failed', 'delivery_unknown'];

    /** Default off; only an exact boolean true (StrictBool) enables. Platform recovery mode always stops it. */
    public function enabled(): bool
    {
        return config('privacy.short_retention.enabled') === true && ! config('platform.recovery_mode');
    }

    /** @return array<string, int> what is due now */
    public function due(): array
    {
        return array_map(fn (array $rule): int => $rule[0]()->count(), $this->rules());
    }

    /** Records the daily run should have removed at least a day ago; more than none while on means that it does not work. */
    public function overdue(): int
    {
        return array_sum(array_map(fn (array $rule): int => $rule[0]()->count(), $this->rules(now()->subDays(2))));
    }

    /** @return array<string, int> what was removed */
    public function apply(int $limit): array
    {
        $done = [];
        foreach ($this->enabled() ? $this->rules() : [] as $name => [$query, $remove, $key]) {
            $done[$name] = 0;
            while ($done[$name] < $limit) {
                $ids = $query()->orderBy($key)->limit(min(self::CHUNK, $limit - $done[$name]))->pluck($key);
                // The conditions are checked again by the statement itself: a row that changed meanwhile stays.
                $removed = $ids->isEmpty() ? 0 : $remove($query()->whereIn($key, $ids));
                $done[$name] += $removed;
                if ($removed === 0) {
                    break;
                }
            }
        }

        return $done;
    }

    /** @return array<string, array{0: Closure(): Builder, 1: Closure(Builder): int, 2: string}> due records, their removal, their key */
    private function rules(?CarbonInterface $now = null): array
    {
        $now ??= now();
        $before = fn (string $policy): string => $now->copy()->subDays(RetentionPolicyDefaults::all()[$policy]['value']['value'])->toDateTimeString();
        $delete = fn (Builder $query): int => $query->delete();
        $mails = fn (string $policy): Builder => DB::table('billing_email_outbox')->whereIn('status', self::FINISHED_MAILS)->where('created_at', '<=', $before($policy));

        // Links of several kinds share a table without saying which is which, so the longest validity counts.
        $links = function (string $broker) use ($now): Builder {
            $table = config('auth.passwords.'.$broker.'.table');
            $minutes = collect((array) config('auth.passwords'))->where('table', $table)->max('expire');

            return DB::table($table)->where('created_at', '<', $now->copy()->subMinutes((int) $minutes)->toDateTimeString());
        };

        return [
            'stripe_event_contents' => [fn (): Builder => DB::table('stripe_webhook_inbox')->where('status', 'processed')->where('created_at', '<=', $before('RET-07'))
                ->whereIn('stripe_event_id', DB::table('stripe_events')->select('stripe_event_id')), $delete, 'id'],
            'mail_contents' => [fn (): Builder => $mails('RET-09')->whereNotNull('payload'), fn (Builder $query): int => $query->update(['payload' => null]), 'id'],
            'mail_records' => [fn (): Builder => $mails('RET-10')->where('notification', '<>', 'order_confirmation'), $delete, 'id'],
            // A failed background task carries its whole content, e-mail addresses included.
            'failed_tasks' => [fn (): Builder => DB::table((string) config('queue.failed.table', 'failed_jobs'))->where('failed_at', '<=', $before('RET-11')), $delete, 'id'],
            // Expired ones only. Laravel removes them by chance, so on a quiet site the IP address could stay for weeks.
            'expired_sessions' => [fn (): Builder => DB::connection(config('session.connection'))->table((string) config('session.table', 'sessions'))
                ->where('last_activity', '<', $now->copy()->subMinutes((int) config('session.lifetime'))->getTimestamp()), $delete, 'id'],
            'expired_password_links' => [fn (): Builder => $links('users'), $delete, 'email'],
            'expired_staff_invitations' => [fn (): Builder => $links('staff_invitations'), $delete, 'email'],
            // Nothing that ever led to a payment, a contract or a tax check: those are evidence. A paid order whose Stripe event could not be
            // processed looks unpaid here, and events do not always name their order, so no order goes while any event is unsettled.
            'unpaid_orders' => [fn (): Builder => DB::table('checkout_intents')->where('created_at', '<=', $now->copy()->subDays(self::UNPAID_ORDER_DAYS)->toDateTimeString())
                ->where('status', '<>', 'completed')->whereNull('completed_at')->whereNull('stripe_subscription_id')->whereNull('billing_identity_id')
                ->where(fn (Builder $query) => $query->whereNull('stripe_payment_status')->orWhere('stripe_payment_status', 'unpaid'))
                ->whereNotExists(fn (Builder $query) => $query->selectRaw('1')->from('subscriptions')->whereColumn('subscriptions.checkout_intent_id', 'checkout_intents.id'))
                ->whereNotExists(fn (Builder $query) => $query->selectRaw('1')->from('stripe_webhook_inbox')->where('status', '<>', 'processed')), $delete, 'id'],
            // VAT number checks of orders that never led to a payment, refused ones included. After the orders: a check an order still names stays.
            'unpaid_order_vat_checks' => [fn (): Builder => DB::table('vat_validations')->whereNull('customer_billing_identity_id')
                ->where('created_at', '<=', $now->copy()->subDays(self::UNPAID_ORDER_DAYS)->toDateTimeString())
                ->whereNotExists(fn (Builder $query) => $query->selectRaw('1')->from('checkout_intents')->whereColumn('checkout_intents.vat_validation_id', 'vat_validations.id')), $delete, 'id'],
        ];
    }
}
