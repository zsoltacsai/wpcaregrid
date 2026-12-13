<?php

namespace App\Connector;

use App\Models\WebsiteJob;
use App\Websites\AuditLog;
use Illuminate\Support\Facades\Log;
use Illuminate\Validation\ValidationException;

/**
 * Queues the fixed, read-only FUNCTIONAL_CHECK after an update that installed something, and turns its result
 * into one honest audit row (docs/REMOTE_UPDATES_PLAN.md 3.1, D3). The level "functional_http" is claimed only when
 * every applicable check passed; fail, attention and unknown never read as passed. It is an HTTP check of the
 * site's own pages, not a purchase or e-mail test, and the wording says so.
 */
final class FunctionalCheckOutcome
{
    public function __construct(private readonly JobQueue $jobs) {}

    /** After an update with status success or partial: queue one check per update, when the Connector can run it. */
    public function queueAfter(WebsiteJob $update): ?WebsiteJob
    {
        if (config('connector.functional_check.auto') !== true || ! $update->type->isUpdate()
            || ! in_array($update->status, [JobStatus::Success, JobStatus::Partial], true)) {
            return null;
        }
        $website = $update->website;
        if ($website->jobs()->where('type', JobType::FunctionalCheck)->where('payload->update_job_uuid', $update->uuid)->exists()) {
            return null;
        }
        $woocommerce = data_get($website->inventory?->woocommerce, 'active') === true;
        $kinds = $woocommerce ? [...FunctionalCheckKinds::BASE, ...FunctionalCheckKinds::WOOCOMMERCE] : FunctionalCheckKinds::BASE;

        try {
            return $this->jobs->queue($website->loadMissing('activeConnector'), JobType::FunctionalCheck, [
                'checks' => $kinds,
                'update_job_uuid' => $update->uuid,
            ], 'system:functional-check');
        } catch (ConnectorError|ValidationException $e) {
            // An older Connector without the capability, a stale evidence snapshot, an inactive plan: no check, no claim.
            Log::info('Functional check not queued.', ['website' => $website->uuid, 'update_job' => $update->uuid, 'reason' => $e instanceof ConnectorError ? $e->getMessage() : 'invalid payload']);

            return null;
        }
    }

    /** A finished FUNCTIONAL_CHECK job becomes one audit row, with the overall outcome computed here. */
    public function record(WebsiteJob $check): void
    {
        $reported = $check->status === JobStatus::Success ? data_get($check->result, 'functional.checks') : null;
        $results = [];
        foreach (FunctionalCheckKinds::ALL as $kind) {
            $result = is_array($reported) ? data_get($reported, $kind.'.result') : null;
            if (in_array($kind, (array) ($check->payload['checks'] ?? []), true)) {
                $results[$kind] = is_string($result) && in_array($result, FunctionalCheckKinds::RESULTS, true) ? $result : 'unknown';
            }
        }
        $overall = FunctionalCheckKinds::overall($results);
        $updateJob = $check->payload['update_job_uuid'] ?? null;

        AuditLog::record($check->website, 'update.functional_check', actor: (string) ($check->requested_by ?: 'system'), data: array_filter([
            'job' => is_string($updateJob) ? $updateJob : null,
            'check_job' => $check->uuid,
            'check_result' => $overall,
            'level' => $overall === 'pass' ? 'functional_http' : 'health_check',
            'checked' => implode(',', array_map(fn (string $kind, string $result) => $kind.':'.$result, array_keys($results), $results)),
        ], static fn ($value) => $value !== null));
    }
}
