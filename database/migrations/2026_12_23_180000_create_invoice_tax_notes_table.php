<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        Schema::create('invoice_tax_notes', function (Blueprint $table) {
            $table->id();
            $table->uuid()->unique();
            $table->foreignId('billing_invoice_id')->unique()->constrained()->restrictOnDelete();
            $table->foreignId('billing_identity_id')->nullable()->constrained('customer_billing_identities')->restrictOnDelete();
            $table->foreignId('vat_validation_id')->nullable()->constrained()->restrictOnDelete();
            $table->char('country_code', 2)->nullable();
            $table->string('state', 16)->index()->comment('checking | decision | ready');
            $table->string('treatment', 32)->nullable()->index();
            $table->json('reasons')->nullable()->comment('why a person has to look, or had to');
            $table->foreignId('same_as_note_id')->nullable()->comment('the earlier decision this one repeats')->constrained('invoice_tax_notes')->restrictOnDelete();
            $table->timestamp('next_check_at')->nullable()->index();
            $table->foreignId('decided_by')->nullable()->constrained('users')->nullOnDelete();
            $table->timestamp('decided_at')->nullable();
            $table->timestamp('reopened_at')->nullable()->comment('the Owner asked for a new look; earlier decisions are not used while it is open');
            $table->string('invoice_number', 64)->nullable();
            $table->date('invoice_date')->nullable()->index();
            $table->unsignedBigInteger('huf_amount')->nullable()->comment('whole forints, as on the invoice');
            $table->timestamp('recorded_at')->nullable();
            $table->timestamps();
        });
    }

    public function down(): void
    {
        Schema::dropIfExists('invoice_tax_notes');
    }
};
