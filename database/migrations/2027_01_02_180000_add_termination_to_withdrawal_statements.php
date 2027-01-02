<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

/** The public termination form (docs/PUBLIC_PURCHASE.md) keeps its statements next to the withdrawal statements. */
return new class extends Migration
{
    public function up(): void
    {
        Schema::table('withdrawal_statements', function (Blueprint $table) {
            $table->string('kind', 20)->default('withdrawal');
            // The rest is filled for a termination only.
            $table->boolean('for_cause')->default(false);
            $table->text('reason')->nullable();
            $table->date('requested_end_on')->nullable();
            // The end of the paid period, when the address belongs to a customer with exactly one running subscription.
            $table->date('period_ends_on')->nullable();
        });
    }

    public function down(): void
    {
        Schema::table('withdrawal_statements', function (Blueprint $table) {
            $table->dropColumn(['kind', 'for_cause', 'reason', 'requested_end_on', 'period_ends_on']);
        });
    }
};
