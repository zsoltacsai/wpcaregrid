<?php

namespace App\Http\Controllers\Operator;

use App\Backups\BackupPolicy;
use App\Connector\RecordUpdateVerification;
use App\Connector\RequestUpdate;
use App\Connector\UnknownUpdateOutcome;
use App\Connector\UpdateRefused;
use App\Http\Controllers\Controller;
use App\Models\Website;
use App\Operator\Refusal;
use App\Release\ProductionOperatorConsole;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Validation\Rule;

/**
 * One update for one explicitly chosen website. Queued as a connector job
 * (never run from here); the site installs it at its next poll, and only
 * the version the operator was shown (target_version, pinned by the server).
 */
class UpdateController extends Controller
{
    public function store(Request $request, Website $website, RequestUpdate $updates, BackupPolicy $policy): RedirectResponse
    {
        // Production: only the websites named for the update_run surface (the release gate already checked the path).
        $production = config('marketing_release.profile') === 'production_owner';
        abort_if($production && ! app(ProductionOperatorConsole::class)->allowsWebsiteAction($website, 'update_run'), 404);
        // Production never updates without the pre-update backup: where the policy does not require one (PROBONO,
        // BACKUP_PRE_UPDATE_REQUIRED=false) the production console refuses, whatever the surface says.
        if ($production && ! $policy->for($website->loadMissing('subscription'))->preUpdateRequired) {
            return back()->with('operator_error', Refusal::flash('PRE_UPDATE_BACKUP_NOT_REQUIRED'));
        }

        $data = $request->validate([
            'kind' => ['required', Rule::in(RequestUpdate::KINDS)],
            'target' => ['required_unless:kind,core', 'nullable', 'string', 'max:191'],
            // The version the page showed. Only compared with the one the server pins
            // from the stored inventory (RequestUpdate), never used as the target.
            'offered_version' => ['nullable', 'string', 'max:191'],
        ]);

        try {
            $job = $updates($website->load(['activeConnector', 'inventory', 'subscription', 'customer']), $data['kind'], $data['target'] ?? null, $data['offered_version'] ?? null, 'operator:'.$request->user()->id);
        } catch (UpdateRefused $e) {
            return back()->with('operator_error', Refusal::flash($e->errorCode));
        }

        return back()->with('status', $job->status->value === 'waiting' ? __('operator.updates.queued_after_backup') : __('operator.updates.queued'));
    }

    /**
     * The operator has looked at the site and understands what the interrupted update left behind.
     * This only lifts the block on a new update for that target; it never declares the update a success.
     */
    public function closeUnknown(Request $request, Website $website, string $job, UnknownUpdateOutcome $unknown): RedirectResponse
    {
        abort_if(config('marketing_release.profile') === 'production_owner'
            && ! app(ProductionOperatorConsole::class)->allowsWebsiteAction($website, 'update_run'), 404);

        if (! $unknown->close($website, $job, 'operator:'.$request->user()->id)) {
            return back()->with('operator_error', __('operator.updates.unknown_not_open'));
        }

        return back()->with('status', __('operator.updates.unknown_closed'));
    }

    /**
     * The operator records what they checked by hand after an installed update. Level "functional_manual":
     * it changes nothing on the site and never alters the update's own result.
     */
    public function verify(Request $request, Website $website, string $job, RecordUpdateVerification $verification): RedirectResponse
    {
        abort_if(config('marketing_release.profile') === 'production_owner'
            && ! app(ProductionOperatorConsole::class)->allowsWebsiteAction($website, 'update_run'), 404);

        $data = $request->validate([
            'checks' => ['required', 'array'],
            'checks.*' => ['nullable', 'string', Rule::in(RecordUpdateVerification::RESULTS)],
            'note' => ['nullable', 'string', 'max:'.RecordUpdateVerification::NOTE_MAX],
        ]);

        try {
            $verification($website, $job, array_filter($data['checks']), $data['note'] ?? null, 'operator:'.$request->user()->id);
        } catch (UpdateRefused $e) {
            return back()->with('operator_error', Refusal::flash($e->errorCode));
        }

        return back()->with('status', __('operator.updates.verify_recorded'));
    }
}
