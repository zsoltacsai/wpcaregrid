<?php

namespace App\Owner;

use App\Backups\BackupStatus;
use App\Backups\ServiceEndRetention;
use App\Backups\Storage\StorageManager;
use App\Billing\RevenueWatch;
use App\Cloudflare\CloudflareDnsException;
use App\Cloudflare\CloudflareDnsService;
use App\Connector\HealthStatus;
use App\Models\Backup;
use App\Models\BillingEmailOutbox;
use App\Models\Connector;
use App\Models\InvoiceTaxNote;
use App\Models\SecurityScan;
use App\Models\Website;
use App\Models\WithdrawalStatement;
use App\Operator\ConnectorState;
use App\Platform\DisasterRecovery\PlatformBackupExpiry;
use App\Pricing\PricingCatalog;
use App\Privacy\AccountClosing;
use App\Privacy\DestructiveRetentionGate;
use App\Privacy\PrivacyRestoreSafety;
use App\Privacy\RetentionSourceScanner;
use App\Privacy\ShortRetention;
use App\Release\BackupSchedulerGate;
use App\Release\ProductionOperatorConsole;
use App\Release\ProductionOwnerMutations;
use App\Release\PublicPurchase;
use App\Release\StagingActiveProfile;
use App\Release\StagingSchedulePolicy;
use App\Release\StagingWorkerQueuePolicy;
use App\Security\ScanStatus;
use App\Security\Vulnerabilities\VulnerabilitySource;
use App\Support\StrictBool;
use Carbon\CarbonImmutable;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\DB;
use Throwable;

/**
 * The owner's system page: is each part configured and working. Reports
 * states, drivers and counts only. Secret values (keys, passwords, tokens,
 * storage credentials) are read solely to tell whether they are set, and
 * never returned, logged or shown. Nothing here calls Stripe or backup storage;
 * the Stripe price check is a separate, explicit action.
 */
final class SystemStatus
{
    public const SCHEDULER_HEARTBEAT = 'system.scheduler_heartbeat';

    public const STRIPE_VERIFICATION = 'system.stripe_verification';

    public function __construct(
        private readonly StorageManager $storage,
        private readonly VulnerabilitySource $vulnerabilities,
    ) {}

    /** @return list<StatusCheck> */
    public function checks(): array
    {
        $checks = [
            $this->application(),
            $this->database(),
            $this->queue(),
            $this->scheduler(),
            $this->connectorApi(),
            $this->stripe(),
            $this->cloudflare(),
            $this->backupStorage(),
            $this->serviceEndDeletion(),
            $this->shortRetention(),
            $this->accountClosing(),
            $this->platformBackupExpiry(),
            $this->securityScanner(),
            $this->mail(),
            $this->safetySwitches(),
            $this->operatorConsole(),
            $this->publicPurchase(),
            $this->invoiceData(),
            $this->revenueWatch(),
            $this->ownerMutations(),
            $this->compatibilityRefresh(),
            $this->privacyRetentionGate(),
            $this->privacyRestoreSafety(),
            $this->privacyExports(),
        ];

        // Only on a deployment that identifies itself as staging-next; nothing changes elsewhere.
        if (StagingActiveProfile::isStagingNextEnvironment()) {
            $checks[] = $this->stagingIsolation();
        }

        return $checks;
    }

    /** Which scheduled tasks run on staging-next and which are held back (task names and reason codes only). */
    private function schedulerSummary(): string
    {
        $held = app(StagingSchedulePolicy::class)->held();
        $total = count(StagingSchedulePolicy::TASKS);
        if ($held === []) {
            return __('owner.system.staging.scheduler_all', ['count' => $total]);
        }

        return __('owner.system.staging.scheduler_held', [
            'running' => $total - count($held),
            'total' => $total,
            'held' => implode(', ', array_map(fn (string $task, string $reason): string => "{$task} ({$reason})", array_keys($held), $held)),
        ]);
    }

    /**
     * Proof that the staging_active profile is confined to the staging stack. Workers, the
     * scheduler and external services are started only after this reads OK. Reason codes
     * only: no key, address, hostname or credential is ever shown.
     */
    private function stagingIsolation(): StatusCheck
    {
        $staging = app(StagingActiveProfile::class);
        $labels = [
            'identity' => __('owner.system.staging.identity'),
            'database' => __('owner.system.staging.database'),
            'stripe' => __('owner.system.staging.stripe'),
            'mail' => __('owner.system.staging.mail'),
            'connector' => __('owner.system.staging.connector'),
            'external' => __('owner.system.staging.external'),
            'scheduler' => __('owner.system.staging.scheduler'),
        ];
        $codes = fn (array $problems): string => $problems === [] ? __('owner.system.staging.proven') : implode(', ', $problems);

        $mailer = (string) config('mail.default');
        $driver = (string) config("mail.mailers.{$mailer}.transport", $mailer);
        $allowlisted = count((array) config('marketing_release.staging_mail_allowlist', []));
        $sink = in_array($driver, ['log', 'array'], true);
        $mail = match (true) {
            $sink => __('owner.system.staging.mail_sink'),
            $allowlisted > 0 => __('owner.system.staging.mail_allowlist', ['count' => $allowlisted]),
            default => __('owner.system.staging.mail_blocked'),
        };
        $details = [
            $labels['mail'] => $mail,
            $labels['connector'] => $this->onOff(config('marketing_release.staging_active_features.connector_api') === true),
            $labels['external'] => $this->onOff(config('marketing_release.staging_active_features.external_services') === true),
            $labels['scheduler'] => $this->schedulerSummary(),
        ];

        if (! StagingActiveProfile::requested()) {
            return new StatusCheck('staging_isolation', HealthStatus::Healthy, __('owner.system.staging.inactive'), $details);
        }

        $identity = $staging->identityProblems();
        $database = $identity === [] ? $staging->databaseProblems() : [];
        $stripe = $staging->stripeProblems();
        $details = [
            $labels['identity'] => $codes($identity),
            $labels['database'] => $identity === [] ? $codes($database) : __('owner.system.staging.skipped'),
            $labels['stripe'] => $stripe === [] ? __('owner.system.staging.stripe_test') : __('owner.system.staging.closed', ['codes' => implode(', ', $stripe)]),
        ] + $details;

        $critical = $identity !== [] || $database !== [] || in_array('stripe_secret_not_test', $stripe, true)
            || in_array('stripe_publishable_not_test', $stripe, true) || in_array('stripe_live_mode_allowed', $stripe, true) || in_array('stripe_mode_not_test', $stripe, true);
        $attention = $stripe !== [] || (! $sink && $allowlisted === 0);

        return new StatusCheck('staging_isolation', match (true) {
            $critical => HealthStatus::Critical,
            $attention => HealthStatus::Attention,
            default => HealthStatus::Healthy,
        }, match (true) {
            $critical => __('owner.system.staging.refused'),
            $attention => __('owner.system.staging.partial'),
            default => __('owner.system.staging.proven_all'),
        }, $details);
    }

    private function privacyRestoreSafety(): StatusCheck
    {
        $state = app(PrivacyRestoreSafety::class)->status();

        return new StatusCheck('privacy_restore_safety', $state['state'] === 'ready' ? HealthStatus::Healthy : HealthStatus::Attention,
            $state['state'] === 'ready'
                ? 'Independent privacy journal integrity is verified; restore replay is required whenever recovery mode is active.'
                : 'Platform recovery must remain quarantined until independent tombstone replay is verified.', [
                    'recovery safety' => strtoupper($state['state']),
                    'blocker' => $state['reason'],
                    'recovery mode' => $state['recovery_mode'] ? 'ON' : 'OFF',
                    'replay required' => $state['replay_required'] ? 'YES' : 'NO',
                    'replay verified' => $state['replay_verified'] ? 'YES' : 'NO',
                    'journal watermark' => $state['journal_watermark'] ?? 'empty',
                    'destructive retention' => 'OFF',
                ]);
    }

    private function privacyExports(): StatusCheck
    {
        try {
            $failed = DB::table('privacy_export_artifacts')->whereIn('status', ['failed', 'cleanup_failed'])->count();
            $stuck = DB::table('privacy_export_artifacts')->whereIn('status', ['queued', 'generating'])
                ->where('updated_at', '<', now('UTC')->subMinutes(30))->count();
            $available = DB::table('privacy_export_artifacts')->where('status', 'available')->count();
        } catch (Throwable) {
            return new StatusCheck('privacy_exports', HealthStatus::Unknown, __('owner.system.summaries.privacy_exports_unknown'), [
                __('owner.system.details.privacy_exports_mode') => 'REPORT ONLY',
            ]);
        }

        $attention = $failed > 0 || $stuck > 0;

        return new StatusCheck('privacy_exports', $attention ? HealthStatus::Attention : HealthStatus::Healthy,
            $attention ? __('owner.system.summaries.privacy_exports_attention') : __('owner.system.summaries.privacy_exports_ok'), [
                __('owner.system.details.privacy_exports_mode') => 'REPORT ONLY',
                __('owner.system.details.privacy_exports_failed') => (string) $failed,
                __('owner.system.details.privacy_exports_stuck') => (string) $stuck,
                __('owner.system.details.privacy_exports_available') => (string) $available,
                __('owner.system.details.privacy_exports_deleted') => '0',
            ]);
    }

    private function privacyRetentionGate(): StatusCheck
    {
        $enabled = app(DestructiveRetentionGate::class)->enabled();
        try {
            $coverage = app(RetentionSourceScanner::class)->scan()['coverage'];
            $pendingReviews = DB::table('privacy_retention_policies')->whereIn('legal_review_status', ['wait_legal', 'provisional'])
                ->orWhereIn('accounting_review_status', ['wait_accounting', 'provisional'])
                ->orWhereIn('security_review_status', ['wait_security', 'provisional'])->count();
        } catch (Throwable) {
            $coverage = 'UNKNOWN';
            $pendingReviews = 0;
        }

        return new StatusCheck('privacy_retention', $enabled ? HealthStatus::Attention : HealthStatus::Healthy, $enabled
            ? __('owner.system.summaries.privacy_retention_requires_review')
            : __('owner.system.summaries.privacy_retention_disabled'), [
                __('owner.system.details.privacy_retention_gate') => $enabled ? __('owner.system.values.on') : __('owner.system.values.off'),
                __('owner.system.details.privacy_retention_mode') => 'REPORT ONLY',
                __('owner.system.details.privacy_retention_coverage') => $coverage,
                __('owner.system.details.privacy_retention_pending_reviews') => (string) $pendingReviews,
            ]);
    }

    private function application(): StatusCheck
    {
        $production = app()->environment('production');
        $debug = (bool) config('app.debug');
        $key = filled(config('app.key'));
        $url = (string) config('app.url');
        $host = strtolower((string) parse_url($url, PHP_URL_HOST));
        $https = str_starts_with($url, 'https://');
        $localUrl = $host === '' || in_array($host, ['localhost', '127.0.0.1', '::1', '[::1]'], true) || str_ends_with($host, '.test') || str_ends_with($host, '.localhost');
        $secureCookie = (bool) config('session.secure');

        return new StatusCheck('application', match (true) {
            ! $key || ($production && ($debug || ! $https || $localUrl)) => HealthStatus::Critical,
            $debug || ($production && ! $secureCookie) => HealthStatus::Attention,
            default => HealthStatus::Healthy,
        }, match (true) {
            ! $key => __('owner.system.summaries.app_key_missing'),
            $production && $debug => __('owner.system.summaries.debug_in_production'),
            $production && $localUrl => __('owner.system.summaries.app_url_local'),
            $production && ! $https => __('owner.system.summaries.app_url_http'),
            $production && ! $secureCookie => __('owner.system.summaries.cookie_not_secure'),
            default => __('owner.system.summaries.running', ['env' => app()->environment()]),
        }, [
            __('owner.system.details.environment') => (string) app()->environment(),
            __('owner.system.details.debug') => $this->onOff($debug),
            __('owner.system.details.app_key') => $this->configured($key),
            __('owner.system.details.https') => $https ? __('owner.system.values.yes') : __('owner.system.values.no'),
            __('owner.system.details.secure_cookie') => $this->onOff($secureCookie),
            __('owner.system.details.php') => PHP_VERSION,
            __('owner.system.details.laravel') => app()->version(),
        ]);
    }

    private function database(): StatusCheck
    {
        try {
            DB::select('select 1');
            $migrator = app('migrator');
            $ran = $migrator->getRepository()->getRan();
            $pending = count(array_diff(array_keys($migrator->getMigrationFiles([database_path('migrations')])), $ran));
        } catch (Throwable) {
            return new StatusCheck('database', HealthStatus::Critical, __('owner.system.summaries.database_unreachable'), [
                __('owner.system.details.driver') => (string) config('database.connections.'.config('database.default').'.driver'),
            ]);
        }

        return new StatusCheck('database', $pending > 0 ? HealthStatus::Attention : HealthStatus::Healthy, $pending > 0
            ? __('owner.system.summaries.migrations_pending', ['count' => $pending])
            : __('owner.system.summaries.connected'), [
                __('owner.system.details.driver') => (string) DB::connection()->getDriverName(),
                __('owner.system.details.pending_migrations') => (string) $pending,
            ]);
    }

    public function queue(): StatusCheck
    {
        $connection = (string) config('queue.default');
        $driver = (string) config("queue.connections.{$connection}.driver");
        $failed = $this->safeCount(fn () => DB::table((string) config('queue.failed.table', 'failed_jobs'))->count());
        $stagingNext = StagingWorkerQueuePolicy::isStagingNext();
        $activeQueue = $stagingNext ? StagingWorkerQueuePolicy::activeQueueName($connection) : null;
        $queueReadFailed = false;
        $oldest = null;
        if ($driver === 'database') {
            try {
                $query = DB::table((string) config("queue.connections.{$connection}.table", 'jobs'))
                    ->whereNull('reserved_at')
                    ->where('available_at', '<=', now()->timestamp);
                if ($stagingNext) {
                    if ($activeQueue === null) {
                        $queueReadFailed = true;
                    } else {
                        $query->where('queue', $activeQueue);
                    }
                }
                if (! $queueReadFailed) {
                    $oldest = $query->min('available_at');
                }
            } catch (Throwable) {
                // An unreadable staging-next queue is not proven healthy.
                $queueReadFailed = $stagingNext;
            }
        }
        $configurationIssues = $stagingNext
            ? StagingWorkerQueuePolicy::queueConfigurationIssues((array) config('monitoring.worker_queues', []))
            : [];
        $scopeUnverified = $stagingNext && ($activeQueue === null || $queueReadFailed || $configurationIssues !== []);
        $waiting = $oldest ? (int) now()->diffInMinutes(CarbonImmutable::createFromTimestamp((int) $oldest), true) : 0;

        // Backup transfers must not be picked up by a second worker while they still run.
        $transferConnection = (string) config('backup.transfer.connection');
        $transferSafe = $driver === 'sync' || (config("queue.connections.{$transferConnection}") !== null
            && (int) config("queue.connections.{$transferConnection}.retry_after") > (int) config('backup.transfer.timeout'));

        $status = match (true) {
            ! $transferSafe => HealthStatus::Critical,
            $scopeUnverified => HealthStatus::Critical,
            $driver === 'sync' && app()->environment('production') => HealthStatus::Attention,
            $waiting > 15 => HealthStatus::Critical,
            $failed > 0 => HealthStatus::Attention,
            default => HealthStatus::Healthy,
        };

        $details = [
            __('owner.system.details.driver') => $driver,
            __('owner.system.details.failed_jobs') => (string) $failed,
            __('owner.system.details.backup_queue') => $driver === 'sync' ? 'sync' : $transferConnection.' / '.config('backup.transfer.queue'),
        ];
        if ($stagingNext) {
            $details[__('owner.system.details.monitored_queue')] = $activeQueue ?? 'unverified';
            $details[__('owner.system.details.intentionally_paused_queues')] = implode(', ', StagingWorkerQueuePolicy::inactiveWorkerQueueNames((array) config('monitoring.worker_queues', []))) ?: '—';
            $details[__('owner.system.details.queue_configuration_issues')] = (string) count($configurationIssues);
        }

        return new StatusCheck('queue', $status, match (true) {
            ! $transferSafe => __('owner.system.summaries.transfer_queue_unsafe'),
            $scopeUnverified => __('owner.system.summaries.queue_scope_unverified'),
            $waiting > 15 => __('owner.system.summaries.queue_stuck', ['minutes' => $waiting]),
            $failed > 0 => __('owner.system.summaries.failed_jobs', ['count' => $failed]),
            default => __('owner.system.summaries.queue_ok', ['driver' => $driver]),
        }, $details);
    }

    public function scheduler(): StatusCheck
    {
        $beat = Cache::get(self::SCHEDULER_HEARTBEAT);
        $last = is_string($beat) ? CarbonImmutable::parse($beat) : null;

        return new StatusCheck('scheduler', match (true) {
            $last === null => HealthStatus::Unknown,
            $last->lt(now()->subMinutes(5)) => HealthStatus::Critical,
            default => HealthStatus::Healthy,
        }, match (true) {
            $last === null => __('owner.system.summaries.scheduler_never'),
            $last->lt(now()->subMinutes(5)) => __('owner.system.summaries.scheduler_stopped'),
            default => __('owner.system.summaries.scheduler_running'),
        }, [
            __('owner.system.details.last_run') => $last?->format('Y-m-d H:i') ?? '—',
        ], notConfigured: $last === null);
    }

    private function connectorApi(): StatusCheck
    {
        $count = function (ConnectorState $state): int {
            $query = Website::query();
            $state->scope($query);

            return $query->count();
        };
        $connected = $count(ConnectorState::Connected);
        $offline = $count(ConnectorState::Stale) + $count(ConnectorState::Disconnected);
        $paired = Connector::where('status', Connector::ACTIVE)->count();

        return new StatusCheck('connector_api', match (true) {
            $paired === 0 => HealthStatus::Unknown,
            $offline > 0 => HealthStatus::Attention,
            default => HealthStatus::Healthy,
        }, match (true) {
            $paired === 0 => __('owner.system.summaries.no_connectors'),
            $offline > 0 => __('owner.system.summaries.connectors_offline', ['count' => $offline]),
            default => __('owner.system.summaries.connectors_reporting'),
        }, [
            __('owner.system.details.connected') => (string) $connected,
            __('owner.system.details.offline') => (string) $offline,
            __('owner.system.details.latest_connector') => (string) config('connector.latest_version'),
        ]);
    }

    private function stripe(): StatusCheck
    {
        $secret = (string) config('services.stripe.secret');
        $mode = match (true) {
            str_starts_with($secret, 'sk_live_') || str_starts_with($secret, 'rk_live_') => __('owner.system.values.live'),
            str_starts_with($secret, 'sk_test_') || str_starts_with($secret, 'rk_test_') => __('owner.system.values.test'),
            default => '—',
        };

        $catalogValid = true;
        $missingIds = 0;
        try {
            foreach (app(PricingCatalog::class)->allPrices() as $price) {
                $missingIds += $price->active && ! $price->hasStripePrice() ? 1 : 0;
            }
        } catch (Throwable) {
            $catalogValid = false;
        }

        $verification = Cache::get(self::STRIPE_VERIFICATION);
        $configured = filled($secret) && filled(config('services.stripe.webhook_secret'));

        return new StatusCheck('stripe', match (true) {
            ! $configured || ! $catalogValid => HealthStatus::Critical,
            $missingIds > 0 || (is_array($verification) && ! $verification['ok']) => HealthStatus::Attention,
            default => HealthStatus::Healthy,
        }, match (true) {
            ! $catalogValid => __('owner.system.summaries.catalog_invalid'),
            ! $configured => __('owner.system.summaries.stripe_not_configured'),
            $missingIds > 0 => __('owner.system.summaries.price_ids_missing', ['count' => $missingIds]),
            default => __('owner.system.summaries.configured'),
        }, [
            __('owner.system.details.secret_key') => $this->configured(filled($secret)),
            __('owner.system.details.publishable_key') => $this->configured(filled(config('services.stripe.key'))),
            __('owner.system.details.webhook_secret') => $this->configured(filled(config('services.stripe.webhook_secret'))),
            __('owner.system.details.mode') => $mode,
            __('owner.system.details.catalog') => $catalogValid ? __('owner.system.values.valid') : __('owner.system.values.invalid'),
            __('owner.system.details.missing_price_ids') => (string) $missingIds,
            __('owner.system.details.last_verification') => is_array($verification)
                ? $verification['at'].' · '.($verification['ok'] ? __('owner.system.values.ok') : __('owner.system.values.problems', ['count' => $verification['problems']]))
                : '—',
        ], notConfigured: ! $configured);
    }

    private function cloudflare(): StatusCheck
    {
        // Switched off (the default): no probe, not even read-only.
        if (! CloudflareDnsService::enabled()) {
            return new StatusCheck('cloudflare', HealthStatus::Unknown, __('owner.system.summaries.cloudflare_disabled'), [
                __('owner.system.details.dns_read') => __('owner.system.values.not_probed'),
            ], notConfigured: true, optional: true);
        }

        $token = filled(config('services.cloudflare.api_token'));
        if (! $token) {
            return new StatusCheck('cloudflare', HealthStatus::Unknown, __('owner.system.summaries.cloudflare_not_configured'), [
                __('owner.system.details.credentials') => __('owner.system.values.not_configured'),
            ], notConfigured: true, optional: true);
        }

        // Staging-next does not contact Cloudflare, not even read-only, until the Owner opens external services.
        if (StagingActiveProfile::externalContactClosed()) {
            return new StatusCheck('cloudflare', HealthStatus::Unknown, __('owner.system.summaries.cloudflare_closed'), [
                __('owner.system.details.credentials') => __('owner.system.values.configured'),
                __('owner.system.details.dns_read') => __('owner.system.values.not_probed'),
            ], notConfigured: true, optional: true);
        }

        try {
            $diagnostic = app(CloudflareDnsService::class)->diagnose();

            return new StatusCheck('cloudflare', HealthStatus::Healthy, __('owner.system.summaries.cloudflare_connected'), [
                __('owner.system.details.credentials') => __('owner.system.values.configured'),
                __('owner.system.details.approved_zones') => (string) count($diagnostic['zones']),
                __('owner.system.details.dns_read') => __('owner.system.values.available'),
                __('owner.system.details.dns_edit') => __('owner.system.values.not_probed'),
            ]);
        } catch (CloudflareDnsException $exception) {
            return new StatusCheck('cloudflare', HealthStatus::Attention, __('owner.system.summaries.cloudflare_unavailable'), [
                __('owner.system.details.credentials') => __('owner.system.values.configured'),
                __('owner.system.details.cloudflare_error') => __('owner.dns.errors.'.$exception->category),
            ]);
        }
    }

    private function backupStorage(): StatusCheck
    {
        $name = $this->storage->defaultName();
        $selected = (string) config('backup.storage');
        $configurationIssue = $selected !== '' ? $this->storage->configurationIssue($selected) : null;
        $verified = $name ? Backup::where('status', BackupStatus::Verified->value)->where('verified_at', '>=', now()->subDays(7))->exists() : false;

        // Uploads are staged on this server before they go to storage: enough free space?
        $staging = (string) config('backup.upload.staging_path');
        $probe = $staging;
        while ($probe !== '' && ! is_dir($probe) && dirname($probe) !== $probe) {
            $probe = dirname($probe);
        }
        $free = is_dir($probe) ? @disk_free_space($probe) : false;
        $needed = (int) config('backup.upload.staging_min_free_mb') * 1024 * 1024;
        $tight = $free !== false && $free < $needed;

        return new StatusCheck('backup_storage', match (true) {
            $name === null => HealthStatus::Critical,
            $tight => HealthStatus::Attention,
            $name === 'local' && app()->environment('production') => HealthStatus::Attention,
            ! $verified => HealthStatus::Unknown,
            default => HealthStatus::Healthy,
        }, match (true) {
            $name === null => $configurationIssue ?? ($selected === '' ? __('owner.system.summaries.storage_not_selected') : __('owner.system.summaries.storage_incomplete')),
            $tight => __('owner.system.summaries.staging_low', ['free' => $this->gib($free), 'needed' => $this->gib($needed)]),
            $name === 'local' && app()->environment('production') => __('owner.system.summaries.storage_local'),
            ! $verified => __('owner.system.summaries.storage_no_recent'),
            default => __('owner.system.summaries.storage_connected'),
        }, [
            __('owner.system.details.provider') => $name ?? ($selected !== '' ? $selected : '—'),
            __('owner.system.details.credentials') => $this->configured($name !== null),
            __('owner.system.details.verified_7_days') => $verified ? __('owner.system.values.yes') : __('owner.system.values.no'),
            __('owner.system.details.staging_free') => $free === false ? '—' : $this->gib($free),
        ], notConfigured: $name === null && $selected === '');
    }

    /** Backups of ended subscriptions past their promised retention time (docs/BACKUP_ENGINE.md). Counts only. */
    private function serviceEndDeletion(): StatusCheck
    {
        $retention = app(ServiceEndRetention::class);
        $overdue = $this->safe(fn () => $retention->overdue());
        $days = $this->safe(fn () => $retention->minimumDays());

        return new StatusCheck('service_end_deletion', match (true) {
            $overdue === null || $days === null => HealthStatus::Unknown,
            $overdue > 0 => HealthStatus::Attention,
            default => HealthStatus::Healthy,
        }, match (true) {
            $overdue === null || $days === null => __('owner.system.summaries.service_end_deletion_unknown'),
            $overdue > 0 => __('owner.system.summaries.service_end_deletion_overdue', ['count' => $overdue]),
            $retention->enabled() => __('owner.system.summaries.service_end_deletion_on', ['days' => $days]),
            default => __('owner.system.summaries.service_end_deletion_off'),
        }, [
            __('owner.system.details.service_end_deletion_switch') => $this->onOff($retention->enabled()),
            __('owner.system.details.service_end_deletion_overdue') => $overdue === null ? '—' : (string) $overdue,
            __('owner.system.details.service_end_deletion_held') => (string) ($this->safe(fn () => $retention->held()) ?? '—'),
        ]);
    }

    /** Finished technical data past the times of the privacy notice (docs/DATA_RETENTION.md). Counts only. */
    private function shortRetention(): StatusCheck
    {
        $retention = app(ShortRetention::class);
        $on = $retention->enabled();
        $overdue = $this->safe(fn () => $retention->overdue());

        return new StatusCheck('short_retention', match (true) {
            $overdue === null => HealthStatus::Unknown,
            $on && $overdue > 0 => HealthStatus::Attention,
            default => HealthStatus::Healthy,
        }, match (true) {
            $overdue === null => __('owner.system.summaries.short_retention_unknown'),
            ! $on => __('owner.system.summaries.short_retention_off'),
            $overdue > 0 => __('owner.system.summaries.short_retention_overdue', ['count' => $overdue]),
            default => __('owner.system.summaries.short_retention_on'),
        }, [
            __('owner.system.details.service_end_deletion_switch') => $this->onOff($on),
            __('owner.system.details.short_retention_overdue') => $overdue === null ? '—' : (string) $overdue,
        ]);
    }

    /** Accounts whose last contract ended more than 90 days ago (docs/DATA_RETENTION.md). Counts only. */
    private function accountClosing(): StatusCheck
    {
        $closing = app(AccountClosing::class);
        $on = $closing->enabled();
        $overdue = $this->safe(fn () => $closing->overdue());

        return new StatusCheck('account_closing', match (true) {
            $overdue === null => HealthStatus::Unknown,
            $on && $overdue > 0 => HealthStatus::Attention,
            default => HealthStatus::Healthy,
        }, match (true) {
            $overdue === null => __('owner.system.summaries.short_retention_unknown'),
            ! $on => __('owner.system.summaries.short_retention_off'),
            $overdue > 0 => __('owner.system.summaries.account_closing_overdue', ['count' => $overdue]),
            default => __('owner.system.summaries.account_closing_on'),
        }, [
            __('owner.system.details.service_end_deletion_switch') => $this->onOff($on),
            __('owner.system.details.short_retention_overdue') => $overdue === null ? '—' : (string) $overdue,
        ]);
    }

    /** Copies of the platform database past their expiry date (docs/PLATFORM_DISASTER_RECOVERY.md). Counts only. */
    private function platformBackupExpiry(): StatusCheck
    {
        $expiry = app(PlatformBackupExpiry::class);
        $on = $expiry->enabled();
        $overdue = $this->safe(fn () => $expiry->overdue());

        return new StatusCheck('platform_backup_expiry', match (true) {
            $overdue === null => HealthStatus::Unknown,
            $on && $overdue > 0 => HealthStatus::Attention,
            default => HealthStatus::Healthy,
        }, match (true) {
            $overdue === null => __('owner.system.summaries.short_retention_unknown'),
            ! $on => __('owner.system.summaries.short_retention_off'),
            $overdue > 0 => __('owner.system.summaries.platform_backup_expiry_overdue', ['count' => $overdue]),
            default => __('owner.system.summaries.platform_backup_expiry_on'),
        }, [
            __('owner.system.details.service_end_deletion_switch') => $this->onOff($on),
            __('owner.system.details.short_retention_overdue') => $overdue === null ? '—' : (string) $overdue,
        ]);
    }

    private function securityScanner(): StatusCheck
    {
        $vulnerabilities = $this->vulnerabilities->available();
        $last = SecurityScan::whereIn('status', [ScanStatus::Completed->value, ScanStatus::Partial->value])->latest('completed_at')->value('completed_at');

        return new StatusCheck('security_scanner', match (true) {
            $last === null => HealthStatus::Unknown,
            ! $vulnerabilities => HealthStatus::Attention,
            default => HealthStatus::Healthy,
        }, match (true) {
            $last === null => __('owner.system.summaries.no_scans'),
            ! $vulnerabilities => __('owner.system.summaries.vulnerabilities_not_configured'),
            default => __('owner.system.summaries.scanner_ok'),
        }, [
            __('owner.system.details.scanner_version') => (string) config('security.scanner_version'),
            __('owner.system.details.vulnerability_source') => $vulnerabilities ? $this->vulnerabilities->name() : __('owner.system.values.not_configured'),
            __('owner.system.details.last_scan') => $last ? CarbonImmutable::parse($last)->format('Y-m-d H:i') : '—',
            __('owner.system.details.remediation') => $this->onOff(StrictBool::parse(config('security.remediation.enabled'))),
        ]);
    }

    private function mail(): StatusCheck
    {
        $mailer = (string) config('mail.default');
        $driver = (string) config("mail.mailers.{$mailer}.transport", $mailer);
        $from = filled(config('mail.from.address'));
        $local = in_array($driver, ['log', 'array'], true);

        return new StatusCheck('mail', match (true) {
            $local && app()->environment('production') => HealthStatus::Critical,
            $local || ! $from => HealthStatus::Attention,
            default => HealthStatus::Healthy,
        }, match (true) {
            $local => __('owner.system.summaries.mail_not_sent', ['driver' => $driver]),
            ! $from => __('owner.system.summaries.mail_no_from'),
            default => __('owner.system.summaries.configured'),
        }, [
            __('owner.system.details.driver') => $driver,
            __('owner.system.details.from_address') => $this->configured($from),
        ], notConfigured: $local);
    }

    /**
     * The switches that allow changes on customer sites. Conservative by
     * default; anything turned on is shown so it is a deliberate decision.
     */
    private function safetySwitches(): StatusCheck
    {
        // The same strict reading as the configuration files (App\Support\StrictBool): "off" is shown as off.
        $switches = [
            'remediation' => StrictBool::parse(config('security.remediation.enabled')),
            'operator_full_admin' => StrictBool::parse(config('admin_access.operator_full_admin')),
            'restore' => StrictBool::parse(config('backup.restore.enabled')),
            'plugin_deactivation' => StrictBool::parse(config('security.remediation.allow_disable_plugin')),
        ];
        $enabled = array_keys(array_filter($switches));

        return new StatusCheck('safety', $enabled === [] ? HealthStatus::Healthy : HealthStatus::Attention, $enabled === []
            ? __('owner.system.summaries.safety_conservative')
            : __('owner.system.summaries.safety_enabled', ['switches' => implode(', ', array_map(fn ($s) => __('owner.system.switches.'.$s), $enabled))]),
            collect($switches)->mapWithKeys(fn ($on, $switch) => [__('owner.system.switches.'.$switch) => $this->onOff($on)])->all() + $this->backupSchedulerDetails());
    }

    /**
     * Detail rows only (read-only): the scheduled-backup switch (BACKUP_SCHEDULER_ENABLED, default off), its gate and the
     * number of listed websites, never the ids. They never change the "safety" status, which scripts/deploy-staging.sh
     * requires to be OK: this switch is closed by its own gate (docs/BACKUP_SCHEDULER.md) and is not one of the
     * dangerous ones.
     *
     * @return array<string, string>
     */
    private function backupSchedulerDetails(): array
    {
        $denial = app(BackupSchedulerGate::class)->denial();

        return [
            __('owner.system.details.backup_scheduler_switch') => $this->onOff(StrictBool::parse(config('backup.scheduler.enabled'))),
            __('owner.system.details.backup_scheduler_gate') => $denial === null ? __('owner.system.values.open') : __('owner.system.values.closed').' ('.$denial.')',
            __('owner.system.details.backup_scheduler_websites') => $this->backupSchedulerWebsites(),
        ];
    }

    /**
     * The production operator console gate (docs/PRODUCTION_OPERATOR_CONSOLE.md). Closed by default. When it was
     * switched on but stays closed, the fixed reason codes are shown; never an e-mail, only how many are pinned.
     */
    private function operatorConsole(): StatusCheck
    {
        $console = app(ProductionOperatorConsole::class);
        if (! $console->requested()) {
            return new StatusCheck('operator_console', HealthStatus::Healthy, __('owner.system.summaries.operator_console_off'), [
                __('owner.system.details.operator_console_state') => __('owner.system.values.closed'),
            ]);
        }
        $problems = $console->featureProblems();
        if (config('marketing_release.production_owner_enabled') !== true || config('marketing_release.profile') !== 'production_owner') {
            array_unshift($problems, 'production_owner_not_eligible');
        }
        $details = [
            __('owner.system.details.operator_console_state') => $problems === [] ? __('owner.system.values.open') : __('owner.system.values.closed'),
            __('owner.system.details.operator_console_pinned') => (string) count($console->allowedEmails()),
        ];
        if ($problems !== []) {
            return new StatusCheck('operator_console', HealthStatus::Attention,
                __('owner.system.summaries.operator_console_refused', ['codes' => implode(', ', $problems)]),
                $details + [__('owner.system.details.operator_console_problems') => implode(', ', $problems)]);
        }

        $details += [
            __('owner.system.details.operator_console_surfaces') => implode(', ', $console->surfaces()),
            __('owner.system.details.operator_console_websites') => (string) count($console->websiteIds()),
        ];
        $scope = $console->actionScopeProblems();
        if ($scope !== []) {
            return new StatusCheck('operator_console', HealthStatus::Attention,
                __('owner.system.summaries.operator_console_actions_closed', ['surfaces' => implode(', ', $console->surfaces()), 'codes' => implode(', ', $scope)]),
                $details + [__('owner.system.details.operator_console_problems') => implode(', ', $scope)]);
        }

        return new StatusCheck('operator_console', HealthStatus::Healthy,
            __('owner.system.summaries.operator_console_open', ['surfaces' => implode(', ', $console->surfaces())]), $details);
    }

    /** Payments whose invoice waits for the Owner (docs/INVOICE_DATA.md). */
    private function invoiceData(): StatusCheck
    {
        // Two hours more than the limit after which a check hands over to a person: one still open then keeps failing.
        $stuck = now()->subHours((int) config('invoice_tax.vat_check_give_up_hours') + 2);
        $waiting = $this->safe(fn () => InvoiceTaxNote::query()->where('state', InvoiceTaxNote::DECISION)
            ->orWhere(fn ($query) => $query->where('state', InvoiceTaxNote::CHECKING)->where('created_at', '<=', $stuck)->where(fn ($open) => $open->whereNull('reopened_at')->orWhere('reopened_at', '<=', now()->subHours(2))))->count());

        if ($waiting === null) {
            return new StatusCheck('invoice_data', HealthStatus::Unknown, __('owner.system.summaries.not_readable'));
        }

        return new StatusCheck('invoice_data', $waiting > 0 ? HealthStatus::Attention : HealthStatus::Healthy, __('owner.system.summaries.'.($waiting > 0 ? 'invoice_data_waiting' : 'invoice_data_ok'), ['count' => $waiting]));
    }

    /** Public purchase on production (docs/PUBLIC_PURCHASE.md): off by default; fixed reason codes when it stays closed. */
    private function publicPurchase(): StatusCheck
    {
        $purchase = app(PublicPurchase::class);
        $details = [
            __('owner.system.details.public_purchase_portal') => $purchase->portalOpen() ? __('owner.system.values.open') : __('owner.system.values.closed'),
            __('owner.system.details.public_purchase_withdrawals') => (string) $this->safeCount(fn () => WithdrawalStatement::query()->where('received_at', '>=', now()->subDays(30))->count()),
            __('owner.system.details.public_purchase_foreign') => $this->onOff(config('marketing_release.production_foreign_sales_enabled') === true),
        ];
        $check = $this->publicPurchaseSale($purchase, $details);
        $waiting = $this->safeCount(fn () => WithdrawalStatement::query()->mailPending()->where('received_at', '<=', now()->subMinutes(15))->count());
        // The contract confirmation is required by law, so one that did not go out must not stay unseen.
        $unconfirmed = $this->safeCount(fn () => BillingEmailOutbox::query()->where('notification', 'order_confirmation')
            ->where(fn ($query) => $query->whereIn('status', ['failed', 'delivery_unknown'])
                ->orWhere(fn ($query) => $query->whereIn('status', ['pending', 'processing'])->where('created_at', '<=', now()->subHours(2))))->count());
        $warnings = array_filter([
            $waiting > 0 ? __('owner.system.summaries.withdrawal_mails_waiting', ['count' => $waiting]) : null,
            $unconfirmed > 0 ? __('owner.system.summaries.order_confirmations_unsent', ['count' => $unconfirmed]) : null,
        ]);

        return $warnings === [] ? $check
            : new StatusCheck('public_purchase', HealthStatus::Attention, implode(' ', [...$warnings, $check->summary]), $details);
    }

    /** @param array<string, string> $details */
    private function publicPurchaseSale(PublicPurchase $purchase, array $details): StatusCheck
    {
        if (! $purchase->requested()) {
            return new StatusCheck('public_purchase', HealthStatus::Healthy, __('owner.system.summaries.public_purchase_off'), $details);
        }
        $problems = $purchase->problems();

        return $problems === []
            ? new StatusCheck('public_purchase', HealthStatus::Healthy, __('owner.system.summaries.public_purchase_open'), $details)
            : new StatusCheck('public_purchase', HealthStatus::Attention, __('owner.system.summaries.public_purchase_refused', ['codes' => implode(', ', $problems)]), $details);
    }

    /** Income near a tax limit (docs/REVENUE_WATCH.md): the Owner tells the accountant. Amounts are on the Owner's page only. */
    private function revenueWatch(): StatusCheck
    {
        $watch = $this->safe(fn () => app(RevenueWatch::class)->status((int) now('Europe/Budapest')->year));
        $status = $watch['status'] ?? null;
        $details = [];
        foreach ($watch['causes'] ?? [] as $cause) {
            $details[$cause['year'].': '.__('owner.revenue_watch.indicators.'.$cause['limit'])] = __('owner.revenue_watch.'.($cause['attention'] ? 'tell_accountant' : 'not_known'));
        }

        return new StatusCheck('revenue_watch', $status ?? HealthStatus::Unknown, __('owner.system.summaries.'.match ($status) {
            null => 'not_readable',
            HealthStatus::Attention => 'revenue_watch_attention',
            HealthStatus::Unknown => 'revenue_watch_unknown',
            default => 'revenue_watch_ok',
        }, ['percent' => config('revenue_watch.attention_percent')]), $details);
    }

    /**
     * The owner changes opened on the production_owner profile (App\Release\ProductionOwnerMutations). Closed by default.
     * When some were named but stay closed, the fixed reason codes are shown, never the configured value.
     */
    private function ownerMutations(): StatusCheck
    {
        $mutations = app(ProductionOwnerMutations::class);
        if (! $mutations->requested()) {
            return new StatusCheck('owner_mutations', HealthStatus::Healthy, __('owner.system.summaries.owner_mutations_off'), [
                __('owner.system.details.owner_mutations_state') => __('owner.system.values.closed'),
            ]);
        }
        $problems = $mutations->problems();
        if ($problems !== []) {
            return new StatusCheck('owner_mutations', HealthStatus::Attention,
                __('owner.system.summaries.owner_mutations_refused', ['codes' => implode(', ', $problems)]), [
                    __('owner.system.details.owner_mutations_state') => __('owner.system.values.closed'),
                    __('owner.system.details.owner_mutations_problems') => implode(', ', $problems),
                ]);
        }

        return new StatusCheck('owner_mutations', HealthStatus::Healthy,
            __('owner.system.summaries.owner_mutations_open', ['names' => implode(', ', $mutations->enabled())]), [
                __('owner.system.details.owner_mutations_state') => __('owner.system.values.open'),
                __('owner.system.details.owner_mutations_open') => implode(', ', $mutations->enabled()),
            ]);
    }

    /** The scheduled compatibility evidence refresh (compatibility:refresh). Off by default; never names a website. */
    private function compatibilityRefresh(): StatusCheck
    {
        $interval = (int) config('compatibility.auto_refresh.interval_minutes');
        if (config('compatibility.auto_refresh.enabled') !== true) {
            return new StatusCheck('compatibility_refresh', HealthStatus::Healthy, __('owner.system.summaries.compatibility_refresh_off'), [
                __('owner.system.details.compatibility_refresh_state') => __('owner.system.values.off'),
            ]);
        }
        $details = [
            __('owner.system.details.compatibility_refresh_state') => __('owner.system.values.on'),
            __('owner.system.details.compatibility_refresh_interval') => (string) $interval,
        ];
        if (config('platform.recovery_mode')) {
            return new StatusCheck('compatibility_refresh', HealthStatus::Attention, __('owner.system.summaries.compatibility_refresh_paused'), $details);
        }

        return new StatusCheck('compatibility_refresh', HealthStatus::Healthy,
            __('owner.system.summaries.compatibility_refresh_on', ['minutes' => $interval]), $details);
    }

    private function gib(int|float $bytes): string
    {
        return number_format($bytes / 1024 ** 3, 1).' GiB';
    }

    private function configured(bool $set): string
    {
        return $set ? __('owner.system.values.configured') : __('owner.system.values.not_configured');
    }

    /** Read-only: how many websites BACKUP_SCHEDULER_WEBSITE_IDS names (never the ids), or that it is unrestricted/invalid. */
    private function backupSchedulerWebsites(): string
    {
        if (app(BackupSchedulerGate::class)->coversAllWebsites()) {
            return __('owner.system.values.all_websites');
        }
        $ids = ProductionOperatorConsole::parseWebsiteIds(config('backup.scheduler.website_ids'));

        return $ids === null ? __('owner.system.values.invalid') : ($ids === [] ? __('owner.system.values.no_list') : (string) count($ids));
    }

    private function onOff(bool $on): string
    {
        return $on ? __('owner.system.values.on') : __('owner.system.values.off');
    }

    private function safe(callable $read): mixed
    {
        try {
            return $read();
        } catch (Throwable) {
            return null;
        }
    }

    private function safeCount(callable $read): int
    {
        return (int) ($this->safe($read) ?? 0);
    }
}
