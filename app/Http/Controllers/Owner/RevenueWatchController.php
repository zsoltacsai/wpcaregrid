<?php

namespace App\Http\Controllers\Owner;

use App\Billing\RevenueWatch;
use Illuminate\View\View;

final class RevenueWatchController
{
    public function __invoke(RevenueWatch $watch): View
    {
        $year = (int) now('Europe/Budapest')->year;

        return view('owner.billing.revenue-watch', ['year' => $year, 'indicators' => $watch->indicators($year), 'groups' => $watch->year($year), 'unmatchedRefunds' => $watch->unmatchedRefundCount()]);
    }
}
