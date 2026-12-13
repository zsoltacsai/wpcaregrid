<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

/**
 * Manual functional checks an operator recorded after an update (docs/REMOTE_UPDATES_PLAN.md 2.6).
 * Append-only: a later check is a new row. The level is "functional_manual", never an automatic test.
 */
return new class extends Migration
{
    public function up(): void
    {
        Schema::create('update_verifications', function (Blueprint $table) {
            $table->id();
            $table->uuid('uuid')->unique();
            $table->foreignId('website_id')->constrained()->cascadeOnDelete();
            $table->foreignId('website_job_id')->constrained('website_jobs')->cascadeOnDelete();
            $table->string('kind', 24)->default('functional_manual');
            // passed: every recorded check passed; failed: at least one failed.
            $table->string('result', 8);
            // {"homepage":"passed","login":"failed"}: only the checks the operator actually did.
            $table->json('checks');
            // Internal; never shown to the customer.
            $table->string('note', 500)->nullable();
            $table->foreignId('operator_user_id')->nullable()->constrained('users')->nullOnDelete();
            $table->timestamp('created_at')->nullable();

            $table->index(['website_job_id', 'id']);
        });
    }

    public function down(): void
    {
        Schema::dropIfExists('update_verifications');
    }
};
