<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

/** Owner notification preferences (per login) and Web Push subscriptions (docs/OWNER_NOTIFICATIONS.md). */
return new class extends Migration
{
    public function up(): void
    {
        Schema::create('owner_notification_preferences', function (Blueprint $table): void {
            $table->id();
            $table->foreignId('user_id')->unique()->constrained('users')->cascadeOnDelete();
            // Severity levels follow MonitoringSeverity: critical, warning (shown as "attention"), info.
            $table->boolean('critical_email')->default(true);
            $table->boolean('critical_push')->default(false);
            $table->boolean('warning_email')->default(true);
            $table->boolean('warning_push')->default(false);
            $table->boolean('info_email')->default(true);
            $table->boolean('info_push')->default(false);
            // False until the Owner saved push choices or the first device was added (which turns push on once).
            $table->boolean('push_customized')->default(false);
            $table->timestamps();
        });

        Schema::create('owner_push_subscriptions', function (Blueprint $table): void {
            $table->id();
            $table->foreignId('user_id')->constrained('users')->cascadeOnDelete();
            $table->char('endpoint_hash', 64);
            $table->text('endpoint');       // encrypted
            $table->text('public_key');     // encrypted (p256dh)
            $table->text('auth_token');     // encrypted
            $table->string('device_name', 80)->nullable();
            $table->timestamp('last_success_at')->nullable();
            $table->timestamp('last_failure_at')->nullable();
            $table->unsignedSmallInteger('failure_count')->default(0);
            $table->timestamps();

            $table->unique(['user_id', 'endpoint_hash'], 'owner_push_sub_user_endpoint_uq');
        });
    }

    public function down(): void
    {
        Schema::dropIfExists('owner_push_subscriptions');
        Schema::dropIfExists('owner_notification_preferences');
    }
};
