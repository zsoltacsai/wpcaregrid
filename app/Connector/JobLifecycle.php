<?php

namespace App\Connector;

use App\AdminAccess\AdminAccessService;
use App\Backups\BackupService;
use App\Backups\PreUpdateBackups;
use App\Backups\RestoreService;
use App\Models\AdminAccessRequest;
use App\Models\SecurityRemediation;
use App\Models\SecurityScan;
use App\Models\WebsiteJob;
use App\Security\RemediationService;
use App\Security\SecurityScanService;
use App\Websites\AuditLog;

/**
 * Tells the backup and restore domains what happened to their connector
 * jobs, so their own state machines follow: delivered → running, and a
 * finished job settles the backup or restore it belongs to.
 */
class JobLifecycle
{
    public function __construct(
        private readonly BackupService $backups,
        private readonly RestoreService $restores,
    ) {}

    public function delivered(WebsiteJob $job): void
    {
        if ($job->type->isBackup() && $job->backup) {
            $this->backups->started($job->backup, $job->connector);
        }

        if ($job->type === JobType::Restore && $job->restore) {
            $this->restores->started($job->restore, $job);
        }

        if ($job->type === JobType::SecurityScan && ($scan = SecurityScan::where('job_id', $job->id)->first())) {
            app(SecurityScanService::class)->started($scan, $job);
        }

        if (in_array($job->type, JobType::securityChanges(), true) && ($remediation = SecurityRemediation::where('job_id', $job->id)->first())) {
            app(RemediationService::class)->started($remediation);
        }

        // Once per job: a job is re-delivered when a poll response was lost.
        if ($job->type->isUpdate() && $job->attempts === 1) {
            AuditLog::record($job->website, 'update.started', data: ['job' => $job->uuid, 'type' => $job->type->value, 'target' => JobQueue::updateTarget($job->payload ?? [])]);
        }
    }

    public function finished(WebsiteJob $job): void
    {
        if ($job->type->isBackup() && $job->backup) {
            $this->backups->jobFinished($job->backup, $job);
        }

        if ($job->type === JobType::Restore && $job->restore) {
            $this->restores->jobFinished($job->restore, $job);
        }

        // Blocked updates (no verified pre-update backup) are recorded as update.blocked instead; an update with no
        // reported result is recorded as update.outcome_unknown, never as failed.
        if (UnknownUpdateOutcome::applies($job)) {
            app(UnknownUpdateOutcome::class)->record($job);
        } elseif ($job->type->isUpdate() && $job->result_code !== PreUpdateBackups::BLOCKED) {
            AuditLog::record($job->website, self::updateEvent($job->status), data: array_filter([
                'job' => $job->uuid,
                'type' => $job->type->value,
                'target' => JobQueue::updateTarget($job->payload ?? []),
                'status' => $job->status->value,
                // Not "code": that key holds backup error codes in the customer's backup activity.
                'result' => $job->result_code ?? ($job->error['code'] ?? null),
                'from_version' => self::versionOf($job->result, 'from_version'),
                'to_version' => self::versionOf($job->result, 'to_version'),
                // What was actually verified: a health check ran only when the connector reported one.
                'checks' => self::checkLevel($job),
                // A skipped plugin update with a proven expired license says so (renewing it is the customer's job).
                'license' => ($expired = ExpiredLicenseNote::forJob($job, $job->website->inventory)) ? 'expired' : null,
                'license_source' => $expired['source'] ?? null,
            ], static fn ($value) => $value !== null));
            // Fixed, read-only HTTP check after something was installed (a no-op without the capability).
            app(FunctionalCheckOutcome::class)->queueAfter($job);
        }

        if ($job->type === JobType::FunctionalCheck) {
            app(FunctionalCheckOutcome::class)->record($job);
        }

        if ($job->type === JobType::SecurityScan && ($scan = SecurityScan::where('job_id', $job->id)->first())) {
            app(SecurityScanService::class)->jobFinished($scan, $job);
        }

        if (in_array($job->type, JobType::securityChanges(), true) && ($remediation = SecurityRemediation::where('job_id', $job->id)->first())) {
            app(RemediationService::class)->jobFinished($remediation, $job);
        }

        if ($job->type === JobType::CreateAdminSession && ($request = AdminAccessRequest::where('job_id', $job->id)->first())) {
            app(AdminAccessService::class)->jobFinished($request, $job);
        }
    }

    /**
     * The audit event for a finished update. A skipped update installed nothing and a partial one installed
     * something that needs attention: neither may read as "completed" or "failed".
     */
    public static function updateEvent(JobStatus $status): string
    {
        return match ($status) {
            JobStatus::Success => 'update.completed',
            JobStatus::Skipped => 'update.not_run',
            JobStatus::Partial => 'update.installed_attention',
            default => 'update.failed',
        };
    }

    /** "health_check" only when the connector reported a health result for an update that installed something; else "none". */
    public static function checkLevel(WebsiteJob $job): string
    {
        $installed = in_array($job->status, [JobStatus::Success, JobStatus::Partial], true);

        return $installed && is_array($job->result['health'] ?? null) ? 'health_check' : 'none';
    }

    private static function versionOf(mixed $result, string $key): ?string
    {
        $value = is_array($result) ? ($result[$key] ?? null) : null;

        return is_string($value) && $value !== '' && strlen($value) <= 64 && preg_match('/^[0-9A-Za-z.+_-]+$/', $value) === 1 ? $value : null;
    }
}
