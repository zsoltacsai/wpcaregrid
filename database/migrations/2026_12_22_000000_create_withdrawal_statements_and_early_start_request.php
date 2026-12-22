<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

/** Consumer withdrawal statements and the express request to start the service within the withdrawal period (docs/PUBLIC_PURCHASE.md). */
return new class extends Migration
{
    public function up(): void
    {
        Schema::create('withdrawal_statements', function (Blueprint $table) {
            $table->id();
            $table->uuid('uuid')->unique();
            $table->string('name', 150);
            $table->string('email', 254)->index();
            $table->string('contract_reference', 200);
            $table->string('locale', 8);
            // Matched by e-mail for the Owner's convenience only; the sender's identity is not proven by it.
            $table->foreignId('customer_id')->nullable()->constrained()->nullOnDelete();
            $table->timestamp('received_at')->index();
            // Null while a mail waits because of the mail limit (App\Mail\WithdrawalMails).
            $table->timestamp('receipt_queued_at')->nullable();
            $table->timestamp('owner_notice_queued_at')->nullable();
            $table->timestamps();
        });

        Schema::table('checkout_intents', function (Blueprint $table) {
            $table->timestamp('early_start_requested_at')->nullable();
        });
    }

    public function down(): void
    {
        Schema::table('checkout_intents', function (Blueprint $table) {
            $table->dropColumn('early_start_requested_at');
        });
        Schema::dropIfExists('withdrawal_statements');
    }
};
