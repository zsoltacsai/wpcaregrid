<?php

namespace App\Console\Commands\Monitoring;

use App\Mail\MonitoringIncidentMail;
use App\Models\MonitoringAlertDelivery;
use App\Models\OwnerPushSubscription;
use App\Monitoring\MonitoringReason;
use App\Monitoring\MonitoringSeverity;
use App\Notifications\Owner\OwnerPushService;
use App\Notifications\Owner\Push\PushMessage;
use Illuminate\Console\Command;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Mail;

final class DeliverMonitoringAlerts extends Command
{
    protected $signature = 'monitoring:deliver-alerts';

    protected $description = 'Deliver the bounded Owner monitoring alert outbox';

    public function handle(): int
    {
        // Push first: a critical alert whose push cannot be delivered falls back to e-mail in this same run.
        $this->deliverPush();

        // SMTP is not an idempotent transaction. If a worker dies while sending,
        // do not blindly retry because the provider may already have accepted it.
        MonitoringAlertDelivery::query()->where('channel', 'email')->where('status', 'sending')
            ->where('last_attempt_at', '<=', now()->subMinutes(10))
            ->update(['status' => 'failed', 'failure_code' => 'delivery_interrupted', 'updated_at' => now()]);

        MonitoringAlertDelivery::query()->where('channel', 'email')->where('status', 'pending')
            ->orderBy('id')->limit(100)->pluck('id')->each(function (int $id): void {
                $claimed = MonitoringAlertDelivery::query()->whereKey($id)->where('status', 'pending')->update([
                    'status' => 'sending', 'attempts' => DB::raw('attempts + 1'), 'last_attempt_at' => now(), 'updated_at' => now(),
                ]);
                if ($claimed !== 1) {
                    return;
                }
                $delivery = MonitoringAlertDelivery::query()->with(['incident', 'recipient'])->find($id);
                try {
                    if (! $delivery || ! $delivery->recipient?->email_verified_at) {
                        MonitoringAlertDelivery::query()->whereKey($id)->update(['status' => 'failed', 'failure_code' => 'recipient_unavailable', 'updated_at' => now()]);

                        return;
                    }
                    Mail::to($delivery->recipient->email)->send(new MonitoringIncidentMail($delivery));
                    MonitoringAlertDelivery::query()->whereKey($id)->where('status', 'sending')->update(['status' => 'sent', 'sent_at' => now(), 'failure_code' => null, 'updated_at' => now()]);
                } catch (\Throwable) {
                    $attempts = (int) MonitoringAlertDelivery::query()->whereKey($id)->value('attempts');
                    MonitoringAlertDelivery::query()->whereKey($id)->where('status', 'sending')->update([
                        'status' => $attempts >= 3 ? 'failed' : 'pending', 'failure_code' => 'mail_transport_failed', 'updated_at' => now(),
                    ]);
                }
            });

        return self::SUCCESS;
    }

    /**
     * Web Push is at-most-once per transition and user: the delivery row is claimed before sending
     * (idempotency key = transition|channel|user) and an interrupted claim is never replayed. The
     * push topic additionally lets the push service replace a duplicate of the same incident.
     */
    private function deliverPush(): void
    {
        MonitoringAlertDelivery::query()->where('channel', 'push')->where('status', 'sending')
            ->where('last_attempt_at', '<=', now()->subMinutes(10))
            ->update(['status' => 'failed', 'failure_code' => 'delivery_interrupted', 'updated_at' => now()]);

        // Repeatable recovery: any critical push that did not arrive (interrupted claim, crash between closing
        // the push row and creating the e-mail row) gets its e-mail, under the same idempotency key.
        // Only rows of critical transitions that still lack their e-mail row are selected, so the batch cannot fill up with others.
        MonitoringAlertDelivery::query()->with(['incident', 'transition'])->where('channel', 'push')
            ->whereIn('status', ['failed', 'skipped'])->where('created_at', '>=', now()->subDays(2))
            ->whereHas('transition', fn ($q) => $q->where('severity', 'critical')
                ->orWhere(fn ($r) => $r->whereNull('severity')->where('event_type', 'resolved')))
            ->whereNotExists(fn ($q) => $q->selectRaw('1')->from('monitoring_alert_deliveries as e')
                ->whereColumn('e.transition_id', 'monitoring_alert_deliveries.transition_id')
                ->whereColumn('e.recipient_user_id', 'monitoring_alert_deliveries.recipient_user_id')
                ->where('e.channel', 'email'))
            ->orderBy('id')->limit(200)->get()->each(fn (MonitoringAlertDelivery $row) => $this->ensureCriticalEmailFallback($row));

        MonitoringAlertDelivery::query()->where('channel', 'push')->where('status', 'pending')
            ->orderBy('id')->limit(100)->pluck('id')->each(function (int $id): void {
                $claimed = MonitoringAlertDelivery::query()->whereKey($id)->where('status', 'pending')->update([
                    'status' => 'sending', 'attempts' => DB::raw('attempts + 1'), 'last_attempt_at' => now(), 'updated_at' => now(),
                ]);
                if ($claimed !== 1) {
                    return;
                }
                $delivery = MonitoringAlertDelivery::query()->with(['incident', 'transition', 'recipient'])->find($id);
                $status = 'failed';
                $code = 'push_failed';
                try {
                    if (! $delivery || ! $delivery->recipient?->email_verified_at) {
                        $code = 'recipient_unavailable';
                    } elseif (! OwnerPushSubscription::query()->where('user_id', $delivery->recipient_user_id)->exists()) {
                        $status = 'skipped';
                        $code = 'push_no_device';
                    } else {
                        $counts = app(OwnerPushService::class)->sendToUser($delivery->recipient, $this->message($delivery));
                        if ($counts['sent'] > 0) {
                            $status = 'sent';
                            $code = null;
                        } elseif ($counts['sent'] === 0 && $counts['failed'] === 0 && $counts['rejected'] === 0 && $counts['gone'] === 0) {
                            $status = 'skipped';
                            $code = 'push_no_device';
                        }
                    }
                } catch (\Throwable) {
                    $code = 'push_failed';
                }
                MonitoringAlertDelivery::query()->whereKey($id)->where('status', 'sending')->update([
                    'status' => $status, 'failure_code' => $code, 'sent_at' => $status === 'sent' ? now() : null, 'updated_at' => now(),
                ]);

                // Critical alerts never end up with no channel: fall back to e-mail when push did not arrive.
                if ($status !== 'sent' && $delivery) {
                    $this->ensureCriticalEmailFallback($delivery);
                }
            });
    }

    private function ensureCriticalEmailFallback(MonitoringAlertDelivery $delivery): void
    {
        // The severity of THIS alert as recorded with its transition, never the incident's current severity:
        // a later escalation must not resurrect an old non-critical alert. A resolved transition carries none
        // of its own; an incident cannot escalate after it is resolved, so its severity is still the alert's.
        $transition = $delivery->transition ?? $delivery->transition()->first();
        $severity = $transition?->severity ?? ($transition?->event_type === 'resolved' ? $delivery->incident?->severity?->value : null);
        if ($severity !== MonitoringSeverity::Critical->value) {
            return;
        }
        MonitoringAlertDelivery::query()->firstOrCreate(
            ['idempotency_key' => hash('sha256', implode('|', [$delivery->transition_id, 'email', $delivery->recipient_user_id]))],
            [
                'incident_id' => $delivery->incident_id, 'transition_id' => $delivery->transition_id,
                'recipient_user_id' => $delivery->recipient_user_id, 'channel' => 'email', 'status' => 'pending',
            ],
        );
    }

    /** Title, a short text and a link to Owner monitoring only: no domain, identifier or secret. */
    private function message(MonitoringAlertDelivery $delivery): PushMessage
    {
        $incident = $delivery->incident;
        $event = in_array($delivery->transition?->event_type, ['opened', 'escalated', 'resolved'], true) ? $delivery->transition->event_type : 'opened';

        return new PushMessage(
            __('owner_notifications.push.'.$event, ['reason' => MonitoringReason::label($incident->reason_code)]),
            __('owner_notifications.push.body', ['severity' => __('owner_notifications.push.severity.'.$incident->severity->value)]),
            route('owner.monitoring.index', [], false),
            substr(hash_hmac('sha256', 'monitoring-incident:'.$incident->id, (string) config('app.key')), 0, 32),
        );
    }
}
