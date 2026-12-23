<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        Schema::table('checkout_intents', function (Blueprint $table) {
            $table->timestamp('business_purpose_declared_at')->nullable();
            $table->foreignId('vat_validation_id')->nullable()->constrained('vat_validations')->restrictOnDelete();
        });
    }

    public function down(): void
    {
        Schema::table('checkout_intents', function (Blueprint $table) {
            $table->dropConstrainedForeignId('vat_validation_id');
            $table->dropColumn('business_purpose_declared_at');
        });
    }
};
