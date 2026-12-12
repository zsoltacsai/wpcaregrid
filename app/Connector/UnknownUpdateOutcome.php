<?php

namespace App\Connector;

use App\Models\Website;
use App\Models\WebsiteEvent;
use App\Models\WebsiteJob;
use App\Websites\AuditLog;
use Illuminate\Support\Collection;

/**
 * An update whose result never arrived (the Connector reports JOB_INTERRUPTED, or the job
 * expired as NOT_REPORTED). Nobody knows what was installed: the update is never re-run, the
 * read-only inventory and health jobs are queued so the operator can see what is on the site
 * now, and a new update for the same target waits until an operator closes the unknown state.
 * The state lives in the audit log (update.outcome_unknown / update.outcome_closed, by job UUID).
 */
final class UnknownUpdateOutcome
{
    public const INTERRUPTED = 'JOB_INTERRUPTED';

    public function __construct(private readonly JobQueue $jobs) {}

    /** Whether a finished update job ended without a known outcome. */
    public static function applies(WebsiteJob $job): bool
    {
        if (! $job->type->isUpdate()) {
            return false;
        }

        return $job->status === JobStatus::Expired
            || ($job->error['code'] ?? null) === self::INTERRUPTED
            || $job->result_code === self::INTERRUPTED;
    }

    /** Records the unknown outcome and queues (once) the read-only pair; never queues an update. */
    public function record(WebsiteJob $job): void
    {
        AuditLog::record($job->website, 'update.outcome_unknown', data: array_filter([
            'job' => $job->uuid,
            'type' => $job->type->value,
            'target' => JobQueue::updateTarget($job->payload ?? []),
            'status' => $job->status->value,
            'result' => $job->result_code ?? ($job->error['code'] ?? null),
        ], static fn ($value) => $value !== null));

        try {
            $this->jobs->refreshCompatibility($job->website, 'system:update-outcome');
        } catch (ConnectorError) {
            // The site cannot take read-only jobs right now (revoked, subscription inactive): the
            // unknown state stays open and the operator sees it; nothing else is queued.
        }
    }

    /** @return Collection<int, WebsiteJob> Update jobs whose unknown outcome nobody has closed yet. */
    public function open(Website $website): Collection
    {
        $events = WebsiteEvent::query()->where('website_id', $website->id)
            ->whereIn('event', ['update.outcome_unknown', 'update.outcome_closed'])->get();
        $closed = $events->where('event', 'update.outcome_closed')->map(fn (WebsiteEvent $e) => $e->data['job'] ?? null)->filter()->all();
        $uuids = $events->where('event', 'update.outcome_unknown')->map(fn (WebsiteEvent $e) => $e->data['job'] ?? null)
            ->filter()->reject(fn ($uuid) => in_array($uuid, $closed, true))->unique()->values();

        return $uuids->isEmpty() ? collect() : $website->jobs()->whereIn('uuid', $uuids)->orderBy('id')->get();
    }

    public function unresolvedFor(Website $website, string $target): bool
    {
        return $this->open($website)->contains(fn (WebsiteJob $job) => JobQueue::updateTarget($job->payload ?? []) === $target);
    }

    /** Operator decision: the unknown outcome is understood. Only for a job of this website that is still open. */
    public function close(Website $website, string $jobUuid, string $actor): bool
    {
        $job = $this->open($website)->firstWhere('uuid', $jobUuid);
        if (! $job) {
            return false;
        }

        AuditLog::record($website, 'update.outcome_closed', actor: $actor, data: [
            'job' => $job->uuid,
            'type' => $job->type->value,
            'target' => JobQueue::updateTarget($job->payload ?? []),
        ]);

        return true;
    }
}
