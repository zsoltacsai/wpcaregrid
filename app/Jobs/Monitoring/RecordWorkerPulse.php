<?php

namespace App\Jobs\Monitoring;

use App\Connector\HealthStatus;
use App\Models\MonitoringResult;
use App\Monitoring\MonitoringEngine;
use App\Monitoring\MonitoringObservation;
use App\Monitoring\MonitoringReason;
use App\Monitoring\MonitoringScope;
use Carbon\CarbonInterface;
use Illuminate\Bus\Queueable;
use Illuminate\Contracts\Queue\ShouldBeUnique;
use Illuminate\Contracts\Queue\ShouldQueue;
use Illuminate\Foundation\Bus\Dispatchable;
use Illuminate\Queue\InteractsWithQueue;
use Illuminate\Queue\SerializesModels;

final class RecordWorkerPulse implements ShouldBeUnique, ShouldQueue
{
    use Dispatchable, InteractsWithQueue, Queueable, SerializesModels;

    public int $tries = 1;

    public int $uniqueFor = 240;

    /** A pulse older than this means no worker of the queue has run a job since (monitoring:run asks for one every 5 minutes). */
    public const MAX_AGE_SECONDS = 900;

    public function __construct(public readonly string $queueName)
    {
        $this->onQueue($queueName);
    }

    public function uniqueId(): string
    {
        return 'monitor-worker-pulse:'.$this->queueName;
    }

    /**
     * When a worker of this queue last really executed a pulse, or null. Only handle() advances it (it is the row's
     * source_at); the dispatcher in RunMonitoring and MonitoringEngine's observed_at/fresh_until bookkeeping must never be
     * read as proof of life, because they are renewed on every monitoring run whether or not a worker exists.
     */
    public static function lastPulseAt(string $queue): ?CarbonInterface
    {
        return MonitoringResult::query()->where('check_id', 'platform.worker')->where('scope', MonitoringScope::Platform->value)
            ->where('subject_type', 'queue')->where('subject_id', $queue)->first()?->source_at;
    }

    public function handle(MonitoringEngine $engine): void
    {
        $previous = self::lastPulseAt($this->queueName);
        $engine->record(new MonitoringObservation(
            'platform.worker', MonitoringScope::Platform, 'queue', $this->queueName,
            HealthStatus::Healthy, null, MonitoringReason::MONITORING_OK, 'queue',
            ['queue' => $this->queueName, 'pulse_age_seconds' => $previous ? now()->diffInSeconds($previous) : null],
            now(), 900, 2, 2,
        ));
    }
}
