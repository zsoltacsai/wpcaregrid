<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        Schema::create('staff_mfa_credentials', function (Blueprint $table) {
            $table->id();
            $table->foreignId('user_id')->unique()->constrained()->cascadeOnDelete();
            $table->string('proof_token', 64); // random per credential; sessions are bound to it
            $table->text('secret'); // encrypted TOTP secret
            $table->text('recovery_codes'); // encrypted JSON list of keyed hashes of unused recovery codes
            $table->unsignedBigInteger('last_used_step')->nullable();
            $table->timestamp('confirmed_at')->nullable();
            $table->timestamps();
        });

        // Durable per-login counter; survives credential deletion. Rotated by every console MFA reset.
        Schema::create('staff_mfa_generations', function (Blueprint $table) {
            $table->foreignId('user_id')->primary()->constrained()->cascadeOnDelete();
            $table->unsignedBigInteger('generation')->default(0);
        });
    }

    public function down(): void
    {
        Schema::dropIfExists('staff_mfa_generations');
        Schema::dropIfExists('staff_mfa_credentials');
    }
};
