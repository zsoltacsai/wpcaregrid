<?php

namespace WPCareGrid\Connector\Jobs\Handlers;

use WPCareGrid\Connector\Health\FunctionalChecker;
use WPCareGrid\Connector\Jobs\InvalidPayload;
use WPCareGrid\Connector\Jobs\JobHandler;
use WPCareGrid\Connector\Jobs\JobResult;

/**
 * FUNCTIONAL_CHECK: fixed read-only HTTP checks of the site's own pages. The server sends check kinds from a closed
 * list; there is no URL, code, hook or selector in the payload (docs/REMOTE_UPDATES_PLAN.md 3.1).
 */
final class FunctionalCheckHandler implements JobHandler
{
    public function __construct(private readonly FunctionalChecker $checker) {}

    public function capability(array $payload = []): string
    {
        return 'functional_check';
    }

    public function validate(array $payload): array
    {
        $unknown = array_diff(array_keys($payload), ['checks', 'update_job_uuid']);
        if ($unknown || ! isset($payload['checks']) || ! is_array($payload['checks']) || ! array_is_list($payload['checks'])) {
            throw new InvalidPayload('Unexpected or missing payload fields.');
        }
        $checks = [];
        foreach ($payload['checks'] as $kind) {
            if (! is_string($kind) || ! in_array($kind, FunctionalChecker::KINDS, true) || in_array($kind, $checks, true)) {
                throw new InvalidPayload('Invalid check kind.');
            }
            $checks[] = $kind;
        }
        if ($checks === []) {
            throw new InvalidPayload('At least one check is required.');
        }
        $update = $payload['update_job_uuid'] ?? null;
        if ($update !== null && ! is_string($update)) {
            throw new InvalidPayload('Invalid UUID.');
        }

        return ['checks' => $checks, 'update_job_uuid' => InvalidPayload::uuid($update)];
    }

    public function handle(array $payload): JobResult
    {
        @set_time_limit(90);
        ignore_user_abort(true);

        return JobResult::success('FUNCTIONAL_CHECKED', ['functional' => ['checks' => $this->checker->run($payload['checks'])]]);
    }
}
