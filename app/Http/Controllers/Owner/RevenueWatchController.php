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
        $year = preg_match('/^20\d{2}$/D', (string) $request->query('year')) === 1 ? min($current, (int) $request->query('year')) : $current;

        return view('owner.billing.revenue-watch', ['year' => $year, 'current' => $current, 'groups' => $watch->groups($year), 'indicators' => $watch->indicators($year), 'unlinkedRefunds' => $watch->unlinkedRefunds()]);
    }
}
