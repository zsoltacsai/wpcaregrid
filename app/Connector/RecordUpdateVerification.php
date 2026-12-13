<?php

namespace App\Connector;

use App\Models\UpdateVerification;
use App\Models\Website;
use App\Websites\Actor;
use App\Websites\AuditLog;

/**
 * An operator records what they checked by hand after an update (level "functional_manual").
 * It never says an automatic functional test ran, and it never changes the update's own outcome.
 */
final class RecordUpdateVerification
{
    /** The fixed list: nothing else can be recorded. WooCommerce items only count as checked when the operator chose them. */
    public const CHECKS = ['homepage', 'login', 'contact_form', 'woo_product', 'woo_cart', 'woo_checkout'];

    public const RESULTS = ['passed', 'failed'];

    public const NOTE_MAX = 500;

    /**
     * @param  array<string, string>  $checks  check => passed|failed; unchecked items are simply absent
     *
     * @throws UpdateRefused
     */
    public function __invoke(Website $website, string $jobUuid, array $checks, ?string $note, string $actor): UpdateVerification
    {
        $job = $website->jobs()->where('uuid', $jobUuid)->first();
        if ($job === null || ! $job->type->isUpdate() || ! in_array($job->status, [JobStatus::Success, JobStatus::Partial], true)) {
            throw new UpdateRefused('UPDATE_NOT_VERIFIABLE');
        }
        $clean = [];
        foreach ($checks as $name => $result) {
            if (in_array($name, self::CHECKS, true) && in_array($result, self::RESULTS, true)) {
                $clean[$name] = $result;
            }
        }
        if ($clean === []) {
            throw new UpdateRefused('NO_CHECKS_RECORDED');
        }
        $result = in_array('failed', $clean, true) ? 'failed' : 'passed';
        $note = $note === null ? null : mb_substr(trim($note), 0, self::NOTE_MAX);

        $verification = UpdateVerification::create([
            'website_id' => $website->id,
            'website_job_id' => $job->id,
            'kind' => 'functional_manual',
            'result' => $result,
            'checks' => $clean,
            'note' => $note === '' ? null : $note,
            'operator_user_id' => Actor::parse($actor)->storedUserId(),
        ]);

        // The customer-facing audit row carries the result and the item names only, never the internal note.
        AuditLog::record($website, 'update.manual_check', actor: $actor, data: [
            'job' => $job->uuid,
            'check_result' => $result,
            'checked' => implode(',', array_keys($clean)),
        ]);

        return $verification;
    }
}
