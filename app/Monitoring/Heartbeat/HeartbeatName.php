<?php

namespace App\Monitoring\Heartbeat;

/** The fixed set of outbound heartbeats. The name is the only thing that is ever logged or printed. */
enum HeartbeatName: string
{
    case Scheduler = 'scheduler';
    case Queue = 'queue';
    case PlatformBackup = 'platform_backup';
    case CustomerBackup = 'customer_backup';

    /** The configured URL (a secret token), or null when this heartbeat is not set up. Never log it. */
    public function url(): ?string
    {
        $url = config('monitoring.heartbeat.urls.'.$this->value);

        return is_string($url) && trim($url) !== '' ? trim($url) : null;
    }

    public function configured(): bool
    {
        return $this->url() !== null;
    }

    /** @return list<string> */
    public static function values(): array
    {
        return array_map(static fn (self $name) => $name->value, self::cases());
    }
}
