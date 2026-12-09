<?php

namespace App\Security;

use App\Models\SecurityFinding;
use App\Models\User;
use App\Models\Website;
use App\Operator\Permission;
use App\Websites\Actor;
use App\Websites\AuditLog;
use Illuminate\Support\Collection;
use Illuminate\Support\Facades\DB;

/**
 * Operator decisions on findings: confirm, false positive, ignore, reopen.
 * Only operators with security.manage; never "remediated" or "quarantined"
 * by hand (those come from completed remediations), and customers have no
 * way to change a finding at all.
 *
 * Group decision (docs/SECURITY_FINDINGS.md, "Group decision"): the open
 * findings of one website with one of GROUP_CODES, decided false positive or
 * ignored in one step with a required reason. The server picks the findings
 * (website + code + open + groupEligible()); the browser never names a
 * finding, a status outside GROUP_STATUSES or another code. Each finding goes
 * through the same transition rule as a single decision, and the existing
 * hash rule (FindingRecorder) reopens any of them whose file changes later.
 */
final class FindingDecisions
{
    /**
     * Codes that may be decided as a group: suspicious_file rules the connector reports as low severity AND low
     * confidence (MALWARE_SCANNING.md). IMAGE_PHP_TAG_IN_IMAGE_DATA is short PHP tag bytes inside JPEG entropy-coded
     * data (usually a coincidence); UPLOADS_HTACCESS is an .htaccess in uploads whose content matched no htaccess rule
     * (any htaccess rule would lead the finding with its own, more serious code). Never malware, vulnerability or
     * integrity findings, never medium/high/critical: those stay single decisions. Adding a code is a code change.
     */
    public const GROUP_CODES = ['IMAGE_PHP_TAG_IN_IMAGE_DATA', 'UPLOADS_HTACCESS'];

    /** The only statuses a group decision sets. */
    public const GROUP_STATUSES = [FindingStatus::FalsePositive, FindingStatus::Ignored];

    /** The required reason of a group decision, after PlainText cleaning (characters). */
    public const GROUP_REASON_MIN = 10;

    public const GROUP_REASON_MAX = 500;

    public function __construct(private readonly SecurityPosture $posture) {}

    /** @throws SecurityRefused */
    public function decide(SecurityFinding $finding, FindingStatus $status, User $by, ?string $note = null): void
    {
        if (! $by->hasOperatorPermission(Permission::SecurityManage)) {
            throw new SecurityRefused('NOT_AUTHORIZED');
        }

        if (! $finding->status->operatorMayChangeTo($status)) {
            throw new SecurityRefused('INVALID_TRANSITION');
        }

        $from = $this->apply($finding, $status, $by, $note !== null && trim($note) !== '' ? mb_substr(trim($note), 0, 500) : null);

        AuditLog::record($finding->website, $status === FindingStatus::Confirmed ? 'security.finding_confirmed' : 'security.finding_status', actor: Actor::user($by)->label(), data: ['finding' => $finding->uuid, 'code' => $finding->code, 'from' => $from->value, 'to' => $status->value]);
        foreach ($finding->incidents()->whereNotIn('status', [IncidentStatus::Resolved->value, IncidentStatus::Closed->value])->get() as $incident) {
            app(IncidentService::class)->log($incident, 'finding', Actor::user($by)->label(), ['finding' => $finding->uuid, 'from' => $from->value, 'to' => $status->value]);
        }

        $this->posture->refresh($finding->website);
    }

    /**
     * May this finding be part of a group decision? An open suspicious_file finding with an allowed code, low severity
     * and low confidence, whose every matched rule is an allowed code, and with a file hash (without one the hash rule
     * could never reopen it). Anything else with the same code stays a single decision.
     */
    public static function groupEligible(SecurityFinding $finding): bool
    {
        $rules = $finding->evidence['rules'] ?? null;

        return $finding->type === FindingType::SuspiciousFile
            && in_array($finding->code, self::GROUP_CODES, true)
            && $finding->status === FindingStatus::Open
            && $finding->severity === Severity::Low
            && $finding->confidence === Confidence::Low
            && is_array($rules) && $rules !== []
            && array_diff($rules, self::GROUP_CODES) === []
            && $finding->sha256() !== null;
    }

    /**
     * The group decisions this website offers right now, one row per allowed code with open findings: how many a
     * group decision would change, the digest of exactly that set (groupDigest(); the form sends it back) and how many
     * open findings with the same code are left for single decisions.
     *
     * @return list<array{code: string, eligible: int, digest: string, excluded: int}>
     */
    public function groups(Website $website): array
    {
        $open = $website->securityFindings()->whereIn('code', self::GROUP_CODES)->where('status', FindingStatus::Open->value)
            ->orderBy('id')->get(['id', 'uuid', 'type', 'code', 'severity', 'confidence', 'status', 'evidence']);

        $groups = [];
        foreach (self::GROUP_CODES as $code) {
            $findings = $open->where('code', $code);
            if ($findings->isEmpty()) {
                continue;
            }
            $eligible = $findings->filter(fn (SecurityFinding $f) => self::groupEligible($f))->values();
            $groups[] = ['code' => $code, 'eligible' => $eligible->count(), 'digest' => self::groupDigest($eligible), 'excluded' => $findings->count() - $eligible->count()];
        }

        return $groups;
    }

    /**
     * The digest of one group: SHA-256 over the "uuid:sha256" line of every finding (each file's hash as stored now),
     * in finding id order. The page shows the set with this digest and the operator confirms it; the decision recomputes
     * it under the row lock, so a finding that left or joined the set, or a file hash that changed, refuses even when
     * the count is the same. The same value is the audit row's findings_digest.
     *
     * @param  Collection<int, SecurityFinding>  $findings
     */
    public static function groupDigest(Collection $findings): string
    {
        return hash('sha256', $findings->sortBy('id')->map(fn (SecurityFinding $f) => $f->uuid.':'.$f->sha256())->implode("\n"));
    }

    /**
     * Decide every group-eligible open finding of this website with this code. $expected and $expectedDigest are the
     * count and the set digest (groupDigest()) the operator saw and confirmed: the set is selected again under a row
     * lock, and a different count or digest now (a finding resolved, a new one reported, a file hash changed) refuses
     * with GROUP_CHANGED, nothing changes. Repeating a finished decision finds nothing open and changes nothing
     * (returns 0, no audit row).
     *
     * @return int the number of findings changed
     *
     * @throws SecurityRefused
     */
    public function decideGroup(Website $website, string $code, FindingStatus $status, User $by, string $reason, int $expected, string $expectedDigest): int
    {
        if (! $by->hasOperatorPermission(Permission::SecurityManage)) {
            throw new SecurityRefused('NOT_AUTHORIZED');
        }
        if (! in_array($code, self::GROUP_CODES, true)) {
            throw new SecurityRefused('GROUP_NOT_ALLOWED');
        }
        if (! in_array($status, self::GROUP_STATUSES, true)) {
            throw new SecurityRefused('INVALID_TRANSITION');
        }
        $reason = PlainText::clean($reason, self::GROUP_REASON_MAX);
        if (mb_strlen($reason) < self::GROUP_REASON_MIN) {
            throw new SecurityRefused('REASON_REQUIRED');
        }

        $actor = Actor::user($by)->label();
        $changed = DB::transaction(function () use ($website, $code, $status, $by, $reason, $expected, $expectedDigest, $actor): int {
            /** @var Collection<int, SecurityFinding> $findings */
            $findings = $website->securityFindings()->where('code', $code)->where('status', FindingStatus::Open->value)
                ->orderBy('id')->lockForUpdate()->get()
                ->filter(fn (SecurityFinding $f) => self::groupEligible($f))->values();

            if ($findings->isEmpty()) {
                return 0;
            }
            // The confirmed set, not only its size: same members, same file hashes (each finding is locked above).
            $digest = self::groupDigest($findings);
            if ($findings->count() !== $expected || ! hash_equals($digest, $expectedDigest)) {
                throw new SecurityRefused('GROUP_CHANGED');
            }

            foreach ($findings as $finding) {
                if (! $finding->status->operatorMayChangeTo($status)) {
                    throw new SecurityRefused('INVALID_TRANSITION');
                }
                $this->apply($finding, $status, $by, $reason);
            }

            AuditLog::record($website, 'security.finding_group_status', actor: $actor, data: [
                'code' => $code, 'type' => FindingType::SuspiciousFile->value, 'from' => FindingStatus::Open->value, 'to' => $status->value,
                'count' => $findings->count(), 'reason' => $reason, 'findings_digest' => $digest,
            ]);

            $incidents = $website->securityIncidents()->whereNotIn('status', [IncidentStatus::Resolved->value, IncidentStatus::Closed->value])
                ->whereHas('findings', fn ($q) => $q->whereIn('security_findings.id', $findings->pluck('id')))->get();
            foreach ($incidents as $incident) {
                $linked = $incident->findings()->whereIn('security_findings.id', $findings->pluck('id'))->count();
                app(IncidentService::class)->log($incident, 'finding', $actor, ['group' => $code, 'count' => $linked, 'from' => FindingStatus::Open->value, 'to' => $status->value]);
            }

            return $findings->count();
        });

        if ($changed > 0) {
            $this->posture->refresh($website);
        }

        return $changed;
    }

    /** Store one decision on the finding (the transition is already checked). Returns the previous status. */
    private function apply(SecurityFinding $finding, FindingStatus $status, User $by, ?string $note): FindingStatus
    {
        $from = $finding->status;
        $finding->forceFill([
            'status' => $status,
            // Confirming is the only way anything becomes "confirmed"; un-confirming falls back to high.
            'confidence' => match (true) {
                $status === FindingStatus::Confirmed => Confidence::Confirmed,
                $finding->confidence === Confidence::Confirmed => Confidence::High,
                default => $finding->confidence,
            },
            'resolved_at' => null,
            'status_changed_at' => now(),
            'status_changed_by_user_id' => $by->id,
            'status_note' => $note,
        ])->save();

        return $from;
    }
}
