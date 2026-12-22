<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        Schema::table('checkout_intents', function (Blueprint $table) {
            $table->foreignId('dpa_document_version_id')->nullable()->constrained('legal_document_versions')->restrictOnDelete();
            $table->char('dpa_document_sha256', 64)->nullable();
        });
    }

    public function down(): void
    {
        Schema::table('checkout_intents', function (Blueprint $table) {
            $table->dropConstrainedForeignId('dpa_document_version_id');
            $table->dropColumn('dpa_document_sha256');
        });
    }
};
