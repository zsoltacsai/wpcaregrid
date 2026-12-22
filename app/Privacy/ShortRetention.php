<?php

namespace App\Privacy;

use Closure;
use Illuminate\Database\Query\Builder;
use Illuminate\Support\Facades\DB;

/**
 * Technical data the privacy notice promises to keep only for a short time (docs/DATA_RETENTION.md).
 *
 * Only finished records go: an event or e-mail still waiting for processing stays, whatever its age. The Stripe event ids stay in
 * stripe_events, so a repeated event is still recognised. The row of a contract confirmation stays: it proves that it was sent.
 */
final class ShortRetention
{
    private const CHUNK = 500;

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

    /** @return array<string, int> what was removed */
    public function apply(int $limit): array
    {
        $done = [];
        foreach ($this->enabled() ? $this->rules() : [] as $name => [$query, $remove]) {
            $done[$name] = 0;
            while ($done[$name] < $limit) {
                $ids = $query()->orderBy('id')->limit(min(self::CHUNK, $limit - $done[$name]))->pluck('id');
                // The conditions are checked again by the statement itself: a row that changed meanwhile stays.
                $removed = $ids->isEmpty() ? 0 : $remove($query()->whereIn('id', $ids));
                $done[$name] += $removed;
                if ($removed === 0) {
                    break;
                }
            }
        }

        return $done;
    }

    /** @return array<string, array{0: Closure(): Builder, 1: Closure(Builder): int}> */
    private function rules(): array
    {
        $delete = fn (Builder $query): int => $query->delete();
        $mails = fn (string $policy): Builder => DB::table('billing_email_outbox')->whereIn('status', self::FINISHED_MAILS)
            ->where('created_at', '<=', $this->before($policy));

        return [
            'stripe_event_contents' => [fn (): Builder => DB::table('stripe_webhook_inbox')->where('status', 'processed')
                ->where('created_at', '<=', $this->before('RET-07'))
                ->whereIn('stripe_event_id', DB::table('stripe_events')->select('stripe_event_id')), $delete],
            'mail_contents' => [fn (): Builder => $mails('RET-09')->whereNotNull('payload'), fn (Builder $query): int => $query->update(['payload' => null])],
            'mail_records' => [fn (): Builder => $mails('RET-10')->where('notification', '<>', 'order_confirmation'), $delete],
            // A failed background task carries its whole content, e-mail addresses included.
            'failed_tasks' => [fn (): Builder => DB::table((string) config('queue.failed.table', 'failed_jobs'))
                ->where('failed_at', '<=', $this->before('RET-11')), $delete],
        ];
    }

    private function before(string $policy): string
    {
        return now()->subDays(RetentionPolicyDefaults::all()[$policy]['value']['value'])->toDateTimeString();
    }
}
