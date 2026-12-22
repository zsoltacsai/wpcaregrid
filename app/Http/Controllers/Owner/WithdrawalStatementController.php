<?php

namespace App\Http\Controllers\Owner;

use App\Http\Controllers\Controller;
use App\Models\WithdrawalStatement;
use Illuminate\Contracts\View\View;

/** Consumer withdrawal statements, newest first. Read-only: refund and cancellation are manual steps in Stripe (docs/PUBLIC_PURCHASE.md). */
class WithdrawalStatementController extends Controller
{
    public function index(): View
    {
        return view('owner.withdrawals.index', [
            'statements' => WithdrawalStatement::query()->with('customer')->latest('id')->paginate(50),
        ]);
    }
}
