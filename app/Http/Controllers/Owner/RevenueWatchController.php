<?php

namespace App\Http\Controllers\Owner;

use App\Billing\RevenueWatch;
use App\Http\Controllers\Controller;
use Illuminate\Contracts\View\View;
use Illuminate\Http\Request;

/** Income against the tax limits (docs/REVENUE_WATCH.md). Reads only. */
final class RevenueWatchController extends Controller
{
    public function __invoke(Request $request, RevenueWatch $watch): View
    {
        $current = (int) now('Europe/Budapest')->year;
        $asked = $request->query('year');
        $year = is_string($asked) && preg_match('/^20\d{2}$/D', $asked) === 1 ? min($current, (int) $asked) : $current;
        $data = $watch->year($year);

        return view('owner.billing.revenue-watch', ['year' => $year, 'current' => $current, 'groups' => $data['groups'], 'withoutNote' => $data['without_note'], 'indicators' => ['exemption' => $data['exemption'], 'eu_private' => $data['eu_private']], 'unlinkedRefunds' => $watch->unlinkedRefunds()]);
    }
}
