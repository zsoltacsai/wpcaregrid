<?php

namespace App\Connector;

use App\Compatibility\CapabilityReadiness;
use App\Compatibility\RequestCompatibilityCheck;
use App\Models\Website;
use App\Models\WebsiteInventory;
use App\Models\WebsiteJob;
use Illuminate\Validation\ValidationException;

/**
 * Asks a site to install one update WordPress offers it. Only updates the
 * site's own inventory lists as available can be requested, one at a time
 * per target. The job goes through JobQueue, so authorisation, capability
 * and the pre-update backup (PreUpdateBackups) apply as for any update.
 *
 * The version to install is pinned by the server from the stored inventory
 * (plugin/theme new_version, core latest_version) and sent as target_version;
 * the Connector skips the update when WordPress offers anything else. The
 * caller sends back the version the operator was shown: it is only compared
 * with the pinned one, never used as the target. A different or missing
 * shown version is refused (UPDATE_OFFER_CHANGED) before anything is queued.
 */
final class RequestUpdate
{
    public const KINDS = ['plugin', 'theme', 'core'];

    public function __construct(private readonly JobQueue $jobs) {}

    /** @throws UpdateRefused */
    public function __invoke(Website $website, string $kind, ?string $identifier, ?string $shownVersion, string $actor): WebsiteJob
    {
        $inventory = $website->inventory;
        $connector = $website->activeConnector;

        [$type, $payload] = match ($kind) {
            'plugin' => [JobType::UpdatePlugin, ['plugin' => (string) $identifier]],
            'theme' => [JobType::UpdateTheme, ['stylesheet' => (string) $identifier]],
            'core' => [JobType::UpdateCore, ['policy' => $this->corePolicy($inventory?->core ?? [])]],
            default => throw new UpdateRefused('INVALID_UPDATE'),
        };

        $available = match ($kind) {
            'plugin' => collect($inventory?->plugins)->contains(fn (array $p) => $p['file'] === $identifier && $p['update_available'] === true),
            'theme' => collect($inventory?->themes)->contains(fn (array $t) => $t['stylesheet'] === $identifier && $t['update_available'] === true),
            'core' => ($inventory?->core['update_available'] ?? null) === true,
        };

        $refusal = match (true) {
            $connector === null => 'NOT_CONNECTED',
            ! $website->allowsServiceOperations() => 'SUBSCRIPTION_INACTIVE',
            ! $connector->can(Capability::Updates) => 'CONNECTOR_OUTDATED',
            $this->inFlight($website, $type, $payload) => 'UPDATE_IN_PROGRESS',
            app(UnknownUpdateOutcome::class)->unresolvedFor($website, JobQueue::updateTarget($payload)) => 'UPDATE_OUTCOME_UNRESOLVED',
            default => null,
        };

        if ($refusal) {
            throw new UpdateRefused($refusal);
        }

        $readiness = $inventory === null
            ? 'COMPATIBILITY_UNKNOWN_OR_STALE'
            : app(CapabilityReadiness::class)->refusal($website, $type, $payload);
        if ($readiness === 'COMPATIBILITY_UNKNOWN_OR_STALE') {
            try {
                app(RequestCompatibilityCheck::class)->request($website, $actor);
            } catch (ConnectorError) {
                throw new UpdateRefused('COMPATIBILITY_CHECK_UNAVAILABLE');
            }

            throw new UpdateRefused('COMPATIBILITY_CHECK_PENDING');
        }
        if ($readiness !== null) {
            throw new UpdateRefused($readiness);
        }

        if (! $available) {
            throw new UpdateRefused('NO_UPDATE_AVAILABLE');
        }

        $target = $this->offeredVersion($inventory, $kind, (string) $identifier);
        if ($target === null) {
            throw new UpdateRefused('TARGET_VERSION_UNKNOWN');
        }
        if ($shownVersion === null || ! hash_equals($target, $shownVersion)) {
            throw new UpdateRefused('UPDATE_OFFER_CHANGED');
        }
        $payload['target_version'] = $target;

        try {
            return $this->jobs->queue($website, $type, $payload, substr($actor, 0, 32));
        } catch (ConnectorError) {
            throw new UpdateRefused('JOB_NOT_ALLOWED');
        } catch (ValidationException) {
            throw new UpdateRefused($type === JobType::UpdateCore ? 'MAJOR_CORE_UPDATE_NOT_ALLOWED' : 'INVALID_UPDATE');
        }
    }

    /** An update for the same target that has not finished yet. */
    private function inFlight(Website $website, JobType $type, array $payload): bool
    {
        return $website->jobs()->where('type', $type)->whereIn('status', [JobStatus::Queued, JobStatus::Waiting, JobStatus::Delivered])->get()
            ->contains(fn (WebsiteJob $job) => JobQueue::updateTarget($job->payload ?? []) === JobQueue::updateTarget($payload));
    }

    /**
     * The version the stored inventory says WordPress offers for this target, or null
     * when it names none the Connector could be pinned to: not a version, "0" (the
     * Connector treats a falsy target as "no pin", so the pin would not hold), or not
     * newer than the installed version the same inventory reports (a downgrade or
     * same-version offer is never pinned, and an unknown installed version cannot be
     * shown to be older).
     */
    private function offeredVersion(?WebsiteInventory $inventory, string $kind, string $identifier): ?string
    {
        $entry = match ($kind) {
            'plugin' => collect($inventory?->plugins)->firstWhere('file', $identifier) ?? [],
            'theme' => collect($inventory?->themes)->firstWhere('stylesheet', $identifier) ?? [],
            'core' => $inventory?->core ?? [],
        };
        $offered = $entry[$kind === 'core' ? 'latest_version' : 'new_version'] ?? null;
        $installed = $entry['version'] ?? null;

        return self::isPinnable($offered) && self::isPinnable($installed) && version_compare($offered, $installed, '>') ? $offered : null;
    }

    /** A version string the Connector can be pinned to and compare with. */
    private static function isPinnable(mixed $version): bool
    {
        return is_string($version) && $version !== '0' && strlen($version) <= 32 && preg_match(JobType::VERSION_PATTERN, $version) === 1;
    }

    /** "7.1.2" → "7.1.3" is minor; "7.1" → "7.2" is a major WordPress release. */
    private function corePolicy(array $core): string
    {
        $branch = fn (?string $version) => implode('.', array_slice(explode('.', (string) $version), 0, 2));

        return isset($core['latest_version']) && $branch($core['latest_version']) !== $branch($core['version'] ?? null) ? 'major' : 'minor';
    }
}
