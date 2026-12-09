<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

/**
 * Human reconciliation markers for Stripe refunds and disputes
 * (docs/BILLING_RECONCILIATION_MARKERS.md). Additive: one row per refunded
 * charge or per dispute, written only from signed, deduplicated webhook
 * events. It holds Stripe identifiers, integer amounts and an Owner
 * workflow status; it never changes a subscription, entitlement or invoice.
 */
return new class extends Migration
{
    public function up(): void
    {
        Schema::create('billing_reconciliation_markers', function (Blueprint $table) {
            $table->id();
            $table->uuid('uuid')->unique();
            $table->string('kind', 16)->comment('refund | dispute');
            // refund: the charge ID (ch_...), dispute: the dispute ID (dp_...)
            $table->string('stripe_object_id');
            $table->string('stripe_charge_id')->nullable()->index();
            $table->string('stripe_payment_intent_id')->nullable()->index();
            // Links are set only when the payment intent resolves to exactly one stored invoice
            // (or the Stripe customer to exactly one customer) and the two agree; otherwise null.
            $table->foreignId('customer_id')->nullable()->constrained()->nullOnDelete();
            $table->foreignId('subscription_id')->nullable()->constrained()->nullOnDelete();
            $table->foreignId('billing_invoice_id')->nullable()->constrained()->nullOnDelete();
            // Minor units as Stripe reports them. refund: cumulative amount refunded; dispute: disputed amount.
            $table->unsignedBigInteger('amount')->nullable();
            $table->char('currency', 3)->nullable();
            $table->unsignedBigInteger('charge_amount')->nullable();
            // Stripe's dispute status as reported (won/lost/...), or "unknown" for a value not recognised. Refunds: null.
            $table->string('external_status', 32)->nullable();
            $table->string('reason', 48)->nullable();
            // Owner workflow: open | acknowledged | resolved.
            $table->string('status', 16)->default('open')->index();
            $table->timestamp('acknowledged_at')->nullable();
            $table->foreignId('acknowledged_by_user_id')->nullable()->constrained('users')->nullOnDelete();
            $table->timestamp('resolved_at')->nullable();
            $table->foreignId('resolved_by_user_id')->nullable()->constrained('users')->nullOnDelete();
            // The event that created the row (replays cannot create a second one) and the newest event applied.
            $table->string('stripe_event_id')->unique();
            $table->string('last_stripe_event_id');
            $table->timestamp('last_stripe_event_at')->nullable();
            $table->timestamps();

            $table->unique(['kind', 'stripe_object_id'], 'billing_markers_kind_object_unique');
            $table->index(['status', 'kind']);
        });
    }

    public function down(): void
    {
        Schema::dropIfExists('billing_reconciliation_markers');
    }
};
