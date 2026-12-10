<?php

namespace App\Console\Commands;

use App\Connector\ConnectorError;
use App\Connector\JobQueue;
use App\Connector\JobType;
use App\Connector\RequestUpdate;
use App\Connector\UpdateRefused;
use App\Models\Website;
use Illuminate\Console\Command;
use Illuminate\Validation\ValidationException;

/**
 * Operator tool: queue a whitelisted job for a website, e.g.
 *   php artisan connector:queue-job <website-uuid> GET_INVENTORY
 *   php artisan connector:queue-job <website-uuid> UPDATE_PLUGIN --payload='{"plugin":"akismet/akismet.php"}' --offered-version=5.4
 *
 * Updates take the same path as the Operator Console (RequestUpdate): only an
 * update the stored inventory offers, pinned to the version it names, after the
 * same checks and the pre-update backup. --offered-version is the version the
 * operator expects; a different one is refused (UPDATE_OFFER_CHANGED). The
 * target version, backup and core policy are always set by the server.
 * --offered-version on any other job type is an error (nothing is queued).
 */
class QueueConnectorJob extends Command
{
    protected $signature = 'connector:queue-job {website : Website UUID} {type : Job type} {--payload= : JSON payload, default an empty object} {--offered-version= : Updates only: the version the stored inventory offers}';

    protected $description = 'Queue a connector job for a website';

    /** The one key each update type takes from the command line. */
    private const UPDATE_KEYS = ['UPDATE_PLUGIN' => ['plugin', 'plugin'], 'UPDATE_THEME' => ['theme', 'stylesheet'], 'UPDATE_CORE' => ['core', null]];

    public function handle(JobQueue $queue, RequestUpdate $updates): int
    {
        $website = Website::where('uuid', $this->argument('website'))->first();
        $type = JobType::tryFrom(strtoupper($this->argument('type')));
        $payload = json_decode((string) ($this->option('payload') ?: '{}'), true);

        if (! $website || ! $type || ! is_array($payload)) {
            $this->error('Unknown website, unsupported job type or invalid JSON payload. Supported: '.implode(', ', array_column(JobType::cases(), 'value')));

            return self::FAILURE;
        }

        if ($type->isUpdate()) {
            return $this->queueUpdate($website, $type, $payload, $updates);
        }

        // Not silently ignored: the operator may have meant an update job.
        if ($this->option('offered-version') !== null) {
            $this->error("--offered-version applies to update jobs only; {$type->value} takes none. Nothing was queued.");

            return self::FAILURE;
        }

        try {
            $job = $queue->queue($website->load('activeConnector'), $type, $payload, 'operator');
        } catch (ConnectorError|ValidationException $e) {
            $this->error($e->getMessage());

            return self::FAILURE;
        }

        $this->info("Queued {$type->value} job {$job->uuid}");

        return self::SUCCESS;
    }

    private function queueUpdate(Website $website, JobType $type, array $payload, RequestUpdate $updates): int
    {
        [$kind, $key] = self::UPDATE_KEYS[$type->value];
        if (array_diff(array_keys($payload), array_filter([$key])) !== [] || ($key !== null && ! is_string($payload[$key] ?? null))) {
            $this->error($key === null
                ? 'UPDATE_CORE takes no payload: the policy, target version and backup are set by the server.'
                : "{$type->value} takes only {\"{$key}\": \"…\"}: the target version and backup are set by the server.");

            return self::FAILURE;
        }

        $offered = $this->option('offered-version');
        if (! is_string($offered) || $offered === '') {
            $this->error('Updates need --offered-version: the version the stored inventory offers for this target.');

            return self::FAILURE;
        }

        try {
            $job = $updates($website->load(['activeConnector', 'inventory', 'subscription', 'customer']), $kind, $key === null ? null : $payload[$key], $offered, 'operator');
        } catch (UpdateRefused $e) {
            $this->error("Update refused: {$e->errorCode}");

            return self::FAILURE;
        }

        $this->info("Queued {$type->value} job {$job->uuid} (target version {$job->payload['target_version']}, status {$job->status->value})");

        return self::SUCCESS;
    }
}
