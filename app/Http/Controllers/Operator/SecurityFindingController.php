<?php

namespace App\Http\Controllers\Operator;

use App\Http\Controllers\Controller;
use App\Models\SecurityFinding;
use App\Models\SecurityQuarantine;
use App\Models\SecurityScan;
use App\Models\Website;
use App\Operator\Permission;
use App\Operator\Refusal;
use App\Release\ProductionOperatorConsole;
use App\Security\FindingDecisions;
use App\Security\FindingStatus;
use App\Security\FindingType;
use App\Security\RemediationService;
use App\Security\RemediationType;
use App\Security\ScanType;
use App\Security\SecurityRefused;
use App\Security\SecurityScanService;
use App\Websites\Actor;
use Illuminate\Contracts\View\View;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Validation\Rule;

/**
 * A website's security in the operator console: scans, findings, finding
 * decisions, remediation and quarantine. The services decide; this only
 * passes the operator's request on.
 */
class SecurityFindingController extends Controller
{
    public function index(Request $request, Website $website, FindingDecisions $decisions): View
    {
        $status = FindingStatus::tryFrom((string) $request->query('status'));
        $type = FindingType::tryFrom((string) $request->query('type'));
        // production_owner: the group decision is offered only while the security_triage surface is open for this website.
        $triageOpen = $request->user()->hasOperatorPermission(Permission::SecurityManage)
            && (config('marketing_release.profile') !== 'production_owner'
                || app(ProductionOperatorConsole::class)->allowsWebsiteAction($website, 'security_triage'));

        return view('operator.security.website', [
            'website' => $website->load(['activeConnector', 'customer']),
            'findings' => $website->securityFindings()->with('statusChangedBy:id,email')
                ->when($status, fn ($q) => $q->where('status', $status), fn ($q) => $q->active())
                ->when($type, fn ($q) => $q->where('type', $type))
                ->orderByRaw("case severity when 'critical' then 4 when 'high' then 3 when 'medium' then 2 when 'low' then 1 else 0 end desc")
                ->latest('last_seen_at')->paginate(50)->withQueryString(),
            'scans' => $website->securityScans()->latest('id')->limit(10)->get(),
            'incidents' => $website->securityIncidents()->latest('id')->limit(10)->get(),
            'quarantines' => $website->securityQuarantines()->latest('id')->limit(20)->get(),
            'remediations' => $website->securityRemediations()->with('finding')->latest('id')->limit(20)->get(),
            'status' => $status,
            'type' => $type,
            'triageGroups' => $triageOpen ? $decisions->groups($website) : [],
        ]);
    }

    public function scan(Request $request, Website $website, SecurityScanService $scans): RedirectResponse
    {
        // Production: only the websites named for the security_scan surface (the release gate already checked the path).
        abort_if(config('marketing_release.profile') === 'production_owner'
            && ! app(ProductionOperatorConsole::class)->allowsWebsiteAction($website, 'security_scan'), 404);

        $data = $request->validate(['type' => ['required', Rule::enum(ScanType::class)]]);

        try {
            $scans->request($website->load(['activeConnector', 'subscription', 'customer', 'inventory']), ScanType::from($data['type']), Actor::user($request->user())->label());
        } catch (SecurityRefused $e) {
            return back()->with('operator_error', Refusal::flash($e->errorCode));
        }

        return back()->with('status', __('operator.security_actions.scan_requested'));
    }

    public function cancel(Request $request, Website $website, SecurityScan $securityScan, SecurityScanService $scans): RedirectResponse
    {
        $scans->cancel($securityScan, Actor::user($request->user())->label());

        return back()->with('status', __('operator.security_actions.scan_cancelled'));
    }

    public function decide(Request $request, Website $website, SecurityFinding $securityFinding, FindingDecisions $decisions): RedirectResponse
    {
        $data = $request->validate([
            'status' => ['required', Rule::in(array_map(fn (FindingStatus $s) => $s->value, FindingStatus::settableByOperator()))],
            'note' => ['nullable', 'string', 'max:500'],
        ]);

        try {
            $decisions->decide($securityFinding, FindingStatus::from($data['status']), $request->user(), $data['note'] ?? null);
        } catch (SecurityRefused $e) {
            return back()->with('operator_error', Refusal::flash($e->errorCode));
        }

        return back()->with('status', __('operator.security_actions.finding_updated'));
    }

    /**
     * Group decision: every group-eligible open finding of this website with one allowed code becomes false positive
     * or ignored. The browser names only the code, the status, the reason and the count and set digest it showed and
     * the operator confirmed; the service picks the findings, refuses any other code and refuses when the set or a file
     * hash changed. Nothing is queued: no job, scan or remediation starts.
     */
    public function triage(Request $request, Website $website, FindingDecisions $decisions): RedirectResponse
    {
        // Production: only the websites named for the security_triage surface (the release gate already checked the path).
        abort_if(config('marketing_release.profile') === 'production_owner'
            && ! app(ProductionOperatorConsole::class)->allowsWebsiteAction($website, 'security_triage'), 404);

        $data = $request->validate([
            'code' => ['required', 'string', 'max:64'],
            'status' => ['required', Rule::in(array_map(fn (FindingStatus $s) => $s->value, FindingDecisions::GROUP_STATUSES))],
            'reason' => ['required', 'string', 'min:'.FindingDecisions::GROUP_REASON_MIN, 'max:'.FindingDecisions::GROUP_REASON_MAX],
            'count' => ['required', 'integer', 'min:1', 'max:100000'],
            'digest' => ['required', 'string', 'regex:/\A[0-9a-f]{64}\z/'],
            'confirm' => ['accepted'],
        ]);
        $status = FindingStatus::from($data['status']);

        try {
            $changed = $decisions->decideGroup($website, $data['code'], $status, $request->user(), $data['reason'], (int) $data['count'], $data['digest']);
        } catch (SecurityRefused $e) {
            return back()->with('operator_error', Refusal::flash($e->errorCode));
        }

        return back()->with('status', $changed > 0
            ? __('operator.security_actions.group_decided', ['count' => $changed, 'code' => $data['code'], 'status' => $status->label()])
            : __('operator.security_actions.group_nothing_open', ['code' => $data['code']]));
    }

    public function remediate(Request $request, Website $website, SecurityFinding $securityFinding, RemediationService $remediations): RedirectResponse
    {
        $data = $request->validate([
            'type' => ['required', Rule::in(array_map(fn (RemediationType $t) => $t->value, array_filter(RemediationType::cases(), fn ($t) => $t !== RemediationType::RestoreQuarantinedFile)))],
            'confirm' => ['accepted'],
        ]);

        try {
            $remediations->request($securityFinding, RemediationType::from($data['type']), $request->user());
        } catch (SecurityRefused $e) {
            return back()->with('operator_error', Refusal::flash($e->errorCode));
        }

        return back()->with('status', __('operator.security_actions.remediation_requested'));
    }

    public function restoreQuarantine(Request $request, Website $website, SecurityQuarantine $securityQuarantine, RemediationService $remediations): RedirectResponse
    {
        $request->validate(['confirm' => ['accepted']]);

        if (! $securityQuarantine->finding) {
            return back()->with('operator_error', Refusal::flash('NOT_QUARANTINED'));
        }

        try {
            $remediations->restoreQuarantine($securityQuarantine, $request->user());
        } catch (SecurityRefused $e) {
            return back()->with('operator_error', Refusal::flash($e->errorCode));
        }

        return back()->with('status', __('operator.security_actions.restore_requested'));
    }
}
