<?php

namespace App\Http\Controllers\Operator;

use App\AdminAccess\AccessLevel;
use App\AdminAccess\ActorType;
use App\AdminAccess\AdminAccessService;
use App\Backups\BackupPolicy;
use App\Backups\OperatorDownloads\OperatorBackupDownloads;
use App\Backups\RestoreService;
use App\Compatibility\CapabilityReadiness;
use App\Compatibility\EvidenceFreshness;
use App\Compatibility\OperationRefusalText;
use App\Compatibility\RequestCompatibilityCheck;
use App\Connector\ConnectorError;
use App\Connector\DisconnectWebsite;
use App\Connector\HealthStatus;
use App\Connector\JobType;
use App\Connector\PairingCodes;
use App\Connector\ReadinessProjection;
use App\Connector\UnknownUpdateOutcome;
use App\Http\Controllers\Controller;
use App\Models\Backup;
use App\Models\Connector;
use App\Models\UpdateVerification;
use App\Models\Website;
use App\Models\WebsiteEvent;
use App\Operator\BackupState;
use App\Operator\ConnectorState;
use App\Operator\Permission;
use App\Operator\Refusal;
use App\Operator\WebsiteDirectory;
use App\Pricing\ProductType;
use App\Release\ProductionOperatorConsole;
use App\Release\ProductionOwnerProfile;
use App\Security\SecurityScanner;
use App\Security\SecurityState;
use Illuminate\Contracts\View\View;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Carbon;
use Illuminate\Support\Facades\Log;

/**
 * Websites in the operator console. Reads anything a permission allows;
 * changes go through the same services as the customer area.
 */
class WebsiteController extends Controller
{
    public function index(Request $request, WebsiteDirectory $directory, SecurityScanner $security): View
    {
        $filters = WebsiteDirectory::filters($request->query());
        $websites = $directory->paginate($filters);

        return view('operator.websites.index', [
            'websites' => $websites,
            'filters' => $filters,
            'security' => $security->summaries($websites->items()),
            'options' => [
                'status' => HealthStatus::cases(),
                'type' => ProductType::cases(),
                'backup' => BackupState::cases(),
                'security' => SecurityState::cases(),
                'connector' => ConnectorState::cases(),
            ],
        ]);
    }

    public function show(Request $request, Website $website, BackupPolicy $policy, RestoreService $restores, AdminAccessService $access, SecurityScanner $security, ReadinessProjection $readinessProjection): View
    {
        $website->load(['customer', 'syntheticFixture', 'subscription', 'activeConnector', 'inventory']);
        $website->loadExists('connectors');
        $user = $request->user();
        $can = fn (Permission $permission) => $user->hasOperatorPermission($permission);
        $connectorState = ConnectorState::of($website);
        $readiness = $readinessProjection->project($website, $website->activeConnector ?? new Connector);

        $backups = $can(Permission::BackupsView) ? $website->backups()->latest('id')->limit(15)->get() : collect();
        $backupPolicy = $policy->for($website);
        $capabilityReadiness = app(CapabilityReadiness::class);
        // production_owner: an action button or link is shown only while the release gate opens its path for this
        // website (the same allowlists, nothing duplicated); elsewhere the route permissions decide alone.
        $production = config('marketing_release.profile') === 'production_owner';
        $actionOpen = fn (string $surface): bool => ! $production || app(ProductionOperatorConsole::class)->allowsWebsiteAction($website, $surface);
        $reachable = fn (string $route): bool => ! $production || app(ProductionOwnerProfile::class)->allowsNavigation($route, [$website]);

        return view('operator.websites.show', [
            'website' => $website,
            'customer' => $website->customer,
            'subscription' => $website->subscription,
            'connector' => $website->activeConnector,
            'inventory' => $website->inventory,
            'capabilitySnapshot' => $website->capabilitySnapshot,
            'connectorState' => $connectorState,
            'readiness' => $readiness,
            'security' => $security->summaries([$website])[$website->id],
            'securityConfigured' => $security->isConfigured(),
            'latestVerified' => $website->backups()->usableRecoveryPoint()->latest('verified_at')->first(),
            'backups' => $backups,
            // Offered only for verified backups of this website while its connector reports in;
            // RestoreService checks all of it again (and more) when the restore is requested.
            'restorable' => $can(Permission::BackupsRestore) && $connectorState === ConnectorState::Connected
                ? $backups->filter(fn (Backup $backup) => $backup->isRestorable() && $restores->refusal($website, $backup, $backup->type) === null)->pluck('id')->all()
                : [],
            // Internal support download: verified, unexpired backups only, for operators holding backups.download while the
            // surface is open for this website (production). OperatorBackupDownloads checks all of it again on the POST.
            'downloadable' => $can(Permission::BackupsDownload) && $can(Permission::BackupsView) && app(OperatorBackupDownloads::class)->enabled() && $actionOpen('backup_download')
                ? $backups->filter(fn (Backup $backup) => $backup->isRestorable())->pluck('id')->all()
                : [],
            'restoreIsolationSupported' => $capabilityReadiness->restoreIsolationSupported($website),
            'restores' => $can(Permission::BackupsView) ? $website->restores()->with('backup')->latest('id')->limit(5)->get() : collect(),
            'backupPolicy' => $backupPolicy,
            'evidence' => app(EvidenceFreshness::class)->of($website),
            // What the capability layer would answer to a backup (of the policy's type) and a scan right now, worded
            // by the shared refusal text; null when the evidence allows it.
            'evidenceRefusals' => [
                'backup' => OperationRefusalText::message($capabilityReadiness->refusal($website, $backupPolicy->type->jobType())),
                'scan' => OperationRefusalText::message($capabilityReadiness->refusal($website, JobType::SecurityScan)),
            ],
            'actions' => [
                'compat_check' => $can(Permission::WebsitesView) && $actionOpen('compat_check'),
                'backup_run' => $can(Permission::BackupsRun) && $actionOpen('backup_run'),
                'security_scan' => $can(Permission::SecurityScan) && $actionOpen('security_scan'),
                // The production console also needs a policy that requires the pre-update backup (the POST refuses otherwise).
                'update_run' => $can(Permission::UpdatesRun) && $actionOpen('update_run')
                    && (! $production || $backupPolicy->preUpdateRequired),
                'security_page' => $can(Permission::SecurityView) && $reachable('operator.websites.security'),
                'monitoring_page' => $reachable('operator.websites.monitoring'),
            ],
            'updateJobs' => $can(Permission::UpdatesView)
                ? $website->jobs()->with('backup')->whereIn('type', [JobType::UpdatePlugin, JobType::UpdateTheme, JobType::UpdateCore])->latest('id')->limit(15)->get()
                : collect(),
            // Event-time facts: the license note of a skipped update is the one recorded when it finished.
            'licenseNotes' => $can(Permission::UpdatesView)
                ? WebsiteEvent::where('website_id', $website->id)->where('event', 'update.not_run')->latest('id')->limit(100)->get()
                    ->filter(fn (WebsiteEvent $event) => ($event->data['license'] ?? null) === 'expired' && is_string($event->data['job'] ?? null))
                    ->mapWithKeys(fn (WebsiteEvent $event) => [$event->data['job'] => $event->data['license_source'] ?? null])
                : collect(),
            'verifications' => $can(Permission::UpdatesView)
                ? UpdateVerification::where('website_id', $website->id)->latest('id')->get()->unique('website_job_id')->keyBy('website_job_id')
                : collect(),
            'unknownUpdates' => $can(Permission::UpdatesView) ? app(UnknownUpdateOutcome::class)->open($website) : collect(),
            'openAccess' => $website->adminAccessRequests()->with('requestedBy')->whereIn('status', ['pending', 'authorized', 'active'])->latest('id')->get(),
            'maintenanceRefusal' => $access->refusal($website, $user, ActorType::Operator, AccessLevel::Maintenance, false),
            'events' => $can(Permission::AuditView) ? $website->events()->with('actorUser')->latest('id')->limit(20)->get() : collect(),
            'pairingCode' => $this->flashedPairingCode(),
        ]);
    }

    public function requestCompatibilityCheck(Request $request, Website $website, RequestCompatibilityCheck $checks): RedirectResponse
    {
        // Production: only the websites named for the compat_check surface (the release gate already checked the path).
        abort_if(config('marketing_release.profile') === 'production_owner'
            && ! app(ProductionOperatorConsole::class)->allowsWebsiteAction($website, 'compat_check'), 404);

        $actor = 'operator:'.$request->user()->id;
        try {
            // The customer portal's service (JobQueue::refreshCompatibility: GET_INVENTORY + SITE_HEALTH only),
            // with one audit row when something was queued.
            $queued = $checks->requestRecorded($website, $actor, $actor, 'operator');
        } catch (ConnectorError) {
            return redirect()->route('operator.websites.show', $website)->with('compatibility_error', __('compatibility.check_unavailable'));
        }

        return redirect()->route('operator.websites.show', $website)->with('status', __($queued ? 'compatibility.check_requested' : 'compatibility.check_pending'));
    }

    /** Re-pair: a new one-time pairing code, shown once. The current connector keeps working until it is used. */
    public function pairingCode(Request $request, Website $website, PairingCodes $codes): RedirectResponse
    {
        if (! $website->allowsServiceOperations() && ! $website->allowsSyntheticConnectorOperations()) {
            return back()->with('operator_error', Refusal::flash('SUBSCRIPTION_INACTIVE'));
        }

        $code = $codes->issue($website, $request->user());
        Log::info('Operator issued a pairing code.', ['operator' => $request->user()->id, 'website' => $website->uuid]);

        return redirect()->route('operator.websites.show', $website)
            ->with('pairing_code', ['code' => $code, 'expires_at' => now()->addSeconds(config('connector.pairing_code_ttl'))->toIso8601String()]);
    }

    public function disconnect(Request $request, Website $website, DisconnectWebsite $disconnect): RedirectResponse
    {
        $request->validate(['confirm' => ['accepted']]);

        $disconnect($website, 'disconnected_by_operator', 'operator:'.$request->user()->id);

        return redirect()->route('operator.websites.show', $website)->with('status', __('operator.connector.disconnected'));
    }

    /** @return array{code: string, expires_at: Carbon}|null */
    private function flashedPairingCode(): ?array
    {
        $flashed = session('pairing_code');

        if (! is_array($flashed) || ! is_string($flashed['code'] ?? null) || ! is_string($flashed['expires_at'] ?? null)) {
            return null;
        }

        return ['code' => $flashed['code'], 'expires_at' => Carbon::parse($flashed['expires_at'])];
    }
}
