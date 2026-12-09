<?php

namespace App\Http\Controllers\Owner;

use App\Billing\ReconciliationMarkers;
use App\Http\Controllers\Controller;
use App\Models\BillingReconciliationMarker as Marker;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\View\View;

/**
 * Refund and dispute markers (docs/BILLING_RECONCILIATION_MARKERS.md). The Owner
 * reads them and marks them acknowledged or resolved; nothing here, or anywhere
 * else, acts on a subscription, an invoice or a customer because of one.
 */
final class BillingMarkerController extends Controller
{
    public function index(Request $request): View
    {
        $status = $request->query('status');
        $status = in_array($status, [Marker::STATUS_OPEN, Marker::STATUS_ACKNOWLEDGED, Marker::STATUS_RESOLVED, 'all'], true) ? $status : Marker::STATUS_OPEN;

        $query = Marker::query()->with(['customer', 'billingInvoice']);
        if ($status !== 'all') {
            $query->where('status', $status);
        }

        return view('owner.billing.markers', [
            'markers' => $query->latest('id')->paginate(25)->withQueryString(),
            'filter' => $status,
            'counts' => Marker::query()->selectRaw('status, count(*) as total')->groupBy('status')->pluck('total', 'status'),
        ]);
    }

    public function acknowledge(Request $request, Marker $marker, ReconciliationMarkers $markers): RedirectResponse
    {
        return $this->move($request, $marker, Marker::STATUS_ACKNOWLEDGED, $markers);
    }

    public function resolve(Request $request, Marker $marker, ReconciliationMarkers $markers): RedirectResponse
    {
        return $this->move($request, $marker, Marker::STATUS_RESOLVED, $markers);
    }

    private function move(Request $request, Marker $marker, string $to, ReconciliationMarkers $markers): RedirectResponse
    {
        $changed = $markers->transition($marker, $to, $request->user('owner'));

        return back()->with($changed ? 'status' : 'owner_error', __($changed ? 'owner.billing_markers.saved' : 'owner.billing_markers.unchanged'));
    }
}
