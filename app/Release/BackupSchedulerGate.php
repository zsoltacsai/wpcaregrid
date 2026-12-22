<?php

namespace App\Release;

/**
 * Whether the scheduled customer backups may run at all (docs/BACKUP_SCHEDULER.md).
 *
 * Fail closed, and independent of the cadence: every one of these must hold.
 *  - BACKUP_SCHEDULER_ENABLED is exactly on (StrictBool). Default off.
 *  - Platform recovery mode is off.
 *  - The release profile permits customer work:
 *      production_owner  -> the controlled pilot is enabled (ProductionPilot) AND BACKUP_SCHEDULER_WEBSITE_IDS names the
 *                           websites (valid, non-empty), or BACKUP_SCHEDULER_ALL_WEBSITES approves all of them;
 *      staging_active    -> allowed here; StagingSchedulePolicy still holds the task until the Owner opens the connector;
 *      anything else (marketing_only, invitation_beta, staging_admin_qa) -> closed, except local/testing environments.
 *  - BACKUP_SCHEDULER_WEBSITE_IDS, when set, is valid; it then restricts every profile to those websites, unless
 *    BACKUP_SCHEDULER_ALL_WEBSITES is exactly on: that explicit approval covers every website and replaces the list.
 *
 * It reads only configuration and names reasons by fixed codes, never values. It does not touch the safety switches:
 * BACKUP_RESTORE_ENABLED and SECURITY_REMEDIATION_ENABLED stay off and are independent of making backups.
 */
final class BackupSchedulerGate
{
    /** A fixed reason code when scheduled backups must not run, or null when they may. */
    public function denial(): ?string
    {
        if (config('backup.scheduler.enabled') !== true) {
            return 'switch_off';
        }
        if (config('platform.recovery_mode')) {
            return 'platform_recovery_mode';
        }

        $ids = ProductionOperatorConsole::parseWebsiteIds(config('backup.scheduler.website_ids'));
        if ($ids === null) {
            return 'website_ids_invalid';
        }

        $profile = config('marketing_release.profile');
        if ($profile === 'production_owner') {
            if (config('marketing_release.production_owner_enabled') !== true) {
                return 'release_profile_closed';
            }
            if (! app(ProductionPilot::class)->enabled()) {
                return 'pilot_closed';
            }
            if ($ids === [] && ! $this->coversAllWebsites()) {
                return 'website_ids_missing';
            }

            return null;
        }
        if ($profile === 'staging_active') {
            return config('marketing_release.staging_active_enabled') === true ? null : 'release_profile_closed';
        }

        return app()->environment(['local', 'testing']) ? null : 'release_profile_closed';
    }

    public function allowed(): bool
    {
        return $this->denial() === null;
    }

    public function coversAllWebsites(): bool
    {
        return config('backup.scheduler.all_websites') === true;
    }

    /** @return list<string>|null lowercase website UUIDs the scheduler is limited to; null = no restriction */
    public function websiteUuids(): ?array
    {
        if ($this->coversAllWebsites()) {
            return null;
        }
        $ids = ProductionOperatorConsole::parseWebsiteIds(config('backup.scheduler.website_ids')) ?? [];

        return $ids === [] ? null : $ids;
    }
}
