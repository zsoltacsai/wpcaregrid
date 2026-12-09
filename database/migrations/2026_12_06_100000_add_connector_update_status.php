<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        Schema::table('connectors', function (Blueprint $table) {
            $table->json('update_status')->nullable();
        });
    }

    public function down(): void
    {
        Schema::table('connectors', fn (Blueprint $table) => $table->dropColumn('update_status'));
    }
};
