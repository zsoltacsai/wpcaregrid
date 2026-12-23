<?php

namespace App\Owner;

use App\Models\AdminAuditEvent;
use App\Models\User;
use Illuminate\Support\Facades\Log;

/**
 * Records what owners change: content, prices, customers and operators,
 * and operator sign-in events (actor_type operator).
 * Entries hold identifiers, field names and codes only, never passwords,
 * tokens, secrets or card data. Website operations are recorded in the
 * per-website audit log (App\Websites\AuditLog) by the services as usual.
 */
final class AdminAudit
{
    public const EVENTS = [
        'owner.signed_in', 'owner.mfa_enrolled', 'owner.mfa_recovery_used', 'owner.mfa_reset',
        'content.created', 'content.updated', 'content.published', 'content.unpublished', 'content.draft_discarded',
        'price.created', 'price.updated', 'price.published', 'price.draft_discarded',
        'customer.updated', 'customer.login_not_linked', 'website.subscription_reattached', 'customer.vat_rechecked', 'customer.vat_review_resolved',
        'synthetic_fixture.provisioned',
        'm14_security_scan_window.opened', 'm14_security_scan_window.scan_bound', 'm14_security_scan_window.closed',
        'monitoring.maintenance_created',
        'owner_notifications.preferences_updated', 'owner_notifications.push_device_added', 'owner_notifications.push_device_removed',
        'privacy.request.created', 'privacy.request.status_changed', 'privacy.provider_task.created', 'privacy.provider_task.status_changed',
        'privacy.closure.impact_previewed', 'privacy.account_access.restricted', 'privacy.account_access.restored', 'privacy.account.closed',
        'privacy.journal.replay_started', 'privacy.journal.replay_completed', 'privacy.journal.replay_blocked', 'privacy.journal.replay_failed',
        'privacy.journal.replay_event_applied', 'privacy.journal.replay_event_blocked',
        'privacy.export.started', 'privacy.export.generated', 'privacy.export.failed', 'privacy.export.owner_retry',
        'privacy.export.owner_revoked', 'privacy.export.expired', 'privacy.export.cleanup_failed',
        'privacy.erasure.preview_created', 'privacy.erasure.preview_invalidated', 'privacy.erasure.plan.owner_approved', 'privacy.erasure.plan.cancelled',
        'privacy.erasure.action.blocked', 'privacy.erasure.synthetic_executed', 'privacy.erasure.partial', 'privacy.erasure.circuit_open', 'privacy.erasure.circuit_reset',
        'privacy.retention.draft_created', 'privacy.retention.preview_created', 'privacy.retention.reporting_activated',
        'privacy.retention.owner_approval_recorded', 'privacy.retention.locked_change_denied',
        'backup.hold_placed', 'backup.hold_released',
        'backup_policy.preview_created', 'backup_policy.preview_stale', 'backup_policy.extension_changed',
        'legal.document.draft_created', 'legal.document.draft_updated', 'legal.document.approval_recorded',
        'legal.document.published', 'legal.document.retired',
        'platform_backup.manual_requested', 'platform_backup.configuration_updated', 'platform_backup.disabled', 'platform_backup.escrow_attested', 'platform_backup.escrow_revoked', 'platform_backup.s3_connection_tested',
        'operator.backup_download_granted', 'operator.backup_download_refused', 'operator.backup_download_completed', 'operator.backup_download_interrupted',
        'operator.invited', 'operator.invitation_resent', 'operator.permissions_changed', 'operator.disabled', 'operator.enabled',
        'operator.sensitive_permission_refused', 'operator.invitation_refused', 'operator.invitation_accepted',
        'operator.signed_in', 'operator.signed_out', 'operator.sign_in_failed', 'operator.mfa_enrolled', 'operator.mfa_recovery_used',
        'operator.session_ended',
        'stripe.verified',
        'stripe_catalogue.previewed', 'stripe_catalogue.preview_failed', 'stripe_catalogue.apply_refused', 'stripe_catalogue.apply_started',
        'stripe_catalogue.object_created', 'stripe_catalogue.price_linked', 'stripe_catalogue.product_linked', 'stripe_catalogue.applied',
        'integration_credential.updated', 'integration_credential.cleared',
        'ai_provider.credential_created', 'ai_provider.credential_replaced', 'ai_provider.credential_removed', 'ai_provider.health_checked',
        'billing_tax.configuration_published', 'billing_tax.seller_profile_published', 'billing_tax.review_proposed', 'billing_tax.intent_snapshot_refreshed', 'billing_tax.tax_decision_approved', 'billing_tax.local_invoice_validation', 'billing_tax.issuance_reconciliation',
        'billing_tax.synthetic_test_prepared', 'billing_tax.synthetic_test_submission_started',
        'billing_tax.synthetic_test_issued', 'billing_tax.synthetic_test_rejected',
        'billing_tax.synthetic_test_ambiguous', 'billing_tax.synthetic_test_reconciled',
        'billing_tax.synthetic_test_cancelled',
        'billing_tax.invoice_data_stopped', 'billing_tax.invoice_data_decided', 'billing_tax.invoice_data_rechecked', 'billing_tax.invoice_data_recorded',
        'billing_tax.eu_sales_reminded',
        'owner_setting.updated', 'owner_settings.mail_test_sent', 'owner_settings.mail_test_failed',
        'dns.record.create_requested', 'dns.record.update_requested', 'dns.record.delete_requested',
        'dns.record.created', 'dns.record.updated', 'dns.record.deleted', 'dns.record.failed',
        'dns.infrastructure.applied', 'dns.infrastructure.failed',
        'coupon.created', 'coupon.updated', 'coupon.activated', 'coupon.deactivated', 'coupon.deleted', 'coupon.redeemed',
        'billing.subscription_change_confirmed', 'billing.subscription_change_payment_failed', 'billing.subscription_change_expired',
        'billing.subscription_change_operator_required', 'billing.subscription_change_late_payment_unapplied',
        'billing.subscription_schedule_unconfirmed',
        'billing.subscription_change_requested', 'billing.subscription_change_failed', 'billing.cancellation_scheduled', 'billing.reactivation_requested',
        'billing.subscription_activated', 'billing.payment_failure', 'billing.grace_started', 'billing.grace_expired', 'billing.payment_recovered', 'billing.payment_received',
        'billing.m11_validation_run',
        'billing_marker.recorded', 'billing_marker.linked', 'billing_marker.updated', 'billing_marker.acknowledged', 'billing_marker.resolved',
        'probono.assigned', 'probono.changed', 'probono.ended', 'probono.started', 'probono.expired',
        'platform_update.notification_failed', 'platform_update.notification_unrecorded',
        'offer.created', 'offer.updated', 'offer.sent', 'offer.accepted', 'offer.declined', 'offer.paid', 'offer.cancelled', 'offer.expired', 'offer.completed',
    ];

    /** @param  array<string, scalar|list<scalar>|null>  $data */
    public static function record(?User $actor, string $event, string $subjectType, string $subjectKey, array $data = []): AdminAuditEvent
    {
        if (! in_array($event, self::EVENTS, true)) {
            throw new \InvalidArgumentException("Unknown admin audit event {$event}.");
        }

        Log::info("Owner event {$event}.", ['owner' => $actor?->id, 'subject' => $subjectType.':'.$subjectKey] + $data);

        return AdminAuditEvent::create([
            'actor_user_id' => $actor?->id,
            'actor_type' => match (true) {
                $actor?->isOwner() === true => 'owner',
                $actor?->isOperator() === true => 'operator',
                default => 'system',
            },
            'event' => $event,
            'subject_type' => $subjectType,
            'subject_key' => mb_substr($subjectKey, 0, 128),
            'data' => $data ?: null,
            'ip_address' => request()->route() ? request()->ip() : null,
        ]);
    }
}
