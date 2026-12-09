<?php

namespace App\Monitoring\Heartbeat;

/**
 * The outcome of one heartbeat condition. Only Healthy sends a ping. NotApplicable (the thing is intentionally off)
 * is deliberately not Healthy: a ping would claim a working service that is not running. It is not Unhealthy either:
 * it is a deliberate absence, so the Owner simply does not create a monitor for it.
 */
enum HeartbeatState: string
{
    case Healthy = 'healthy';
    case Unhealthy = 'unhealthy';
    case NotApplicable = 'not_applicable';
}
