<?php

namespace App\Console\Commands\Monitoring;

use App\Monitoring\Heartbeat\HeartbeatConditions;
use App\Monitoring\Heartbeat\HeartbeatName;
use App\Monitoring\Heartbeat\HeartbeatPinger;
use App\Monitoring\Heartbeat\HeartbeatState;
use Illuminate\Console\Command;

/**
 * Push monitoring (docs/MONITORING_HEARTBEATS.md): one HTTPS GET to the configured URL, and only while the matching
 * condition holds, so a missing ping is what raises the external alert. Nothing is sent when no URL is configured.
 * Output and logs carry the heartbeat name and a fixed result only, never the URL. A failed ping exits 0 so it can
 * never disturb the scheduler.
 */
final class SendHeartbeat extends Command
{
    protected $signature = 'monitoring:heartbeat {name : scheduler, queue, platform_backup or customer_backup}';

    protected $description = 'Ping an external heartbeat URL, only while its health condition holds';

    public function handle(HeartbeatConditions $conditions, HeartbeatPinger $pinger): int
    {
        $name = HeartbeatName::tryFrom((string) $this->argument('name'));
        if ($name === null) {
            $this->components->error('Unknown heartbeat. Use one of: '.implode(', ', HeartbeatName::values()).'.');

            return self::FAILURE;
        }
        if (! $name->configured()) {
            $this->line("{$name->value}: not_configured");

            return self::SUCCESS;
        }

        $state = $conditions->evaluate($name);
        if ($state !== HeartbeatState::Healthy) {
            $this->line("{$name->value}: {$state->value} (no ping)");

            return self::SUCCESS;
        }

        $this->line("{$name->value}: {$pinger->ping($name)}");

        return self::SUCCESS;
    }
}
