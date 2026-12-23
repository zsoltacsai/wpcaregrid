<?php

use App\Http\Controllers\Auth\StaffMfaController;
use App\Http\Controllers\Owner\AiProviderHealthController;
use App\Http\Controllers\Owner\BackupRetentionPolicyController;
use App\Http\Controllers\Owner\BillingMarkerController;
use App\Http\Controllers\Owner\CloudflareDnsController;
use App\Http\Controllers\Owner\ContentController;
use App\Http\Controllers\Owner\CouponController;
use App\Http\Controllers\Owner\CustomerController;
use App\Http\Controllers\Owner\DashboardController;
use App\Http\Controllers\Owner\IntegrationCredentialController;
use App\Http\Controllers\Owner\InternalPlanController;
use App\Http\Controllers\Owner\InvoiceDataController;
use App\Http\Controllers\Owner\InvoiceIntentController;
use App\Http\Controllers\Owner\InvoiceIntentTaxReviewController;
use App\Http\Controllers\Owner\LegalDocumentController;
use App\Http\Controllers\Owner\LoginController;
use App\Http\Controllers\Owner\M11LifecycleValidationController;
use App\Http\Controllers\Owner\MonitoringController;
use App\Http\Controllers\Owner\NotificationSettingsController;
use App\Http\Controllers\Owner\OperatorController;
use App\Http\Controllers\Owner\OwnerPwaController;
use App\Http\Controllers\Owner\OwnerSettingsController;
use App\Http\Controllers\Owner\PlatformBackupsController;
use App\Http\Controllers\Owner\PlatformUpdatesController;
use App\Http\Controllers\Owner\PricingController;
use App\Http\Controllers\Owner\PrivacyClosureController;
use App\Http\Controllers\Owner\PrivacyExecutionPlanController;
use App\Http\Controllers\Owner\PrivacyRequestController;
use App\Http\Controllers\Owner\PrivacyRetentionController;
use App\Http\Controllers\Owner\RecoveryOfferController;
use App\Http\Controllers\Owner\RevenueWatchController;
use App\Http\Controllers\Owner\SellerTaxProfileController;
use App\Http\Controllers\Owner\SeoController;
use App\Http\Controllers\Owner\StripeCatalogueController;
use App\Http\Controllers\Owner\SyntheticSzamlazzTestController;
use App\Http\Controllers\Owner\SystemController;
use App\Http\Controllers\Owner\VatVerificationController as OwnerVatVerificationController;
use App\Http\Controllers\Owner\WebsiteController;
use App\Http\Controllers\Owner\WithdrawalStatementController;
use App\Models\Promotion;
use App\Models\User;
use Illuminate\Support\Facades\Route;

/*
| Owner administration (docs/OWNER_ADMIN.md). Its own guard and login;
| customers and operators are never authenticated here. Every route below
| the login needs the owner role (middleware "owner") and names the ability
| it requires (can:owner.*); a test checks that none is missing. Changes
| are rate limited and audited (admin_audit_events).
*/

// Only operator logins: a customer or owner ID in the URL is a 404.
Route::bind('operatorUser', fn (string $value) => User::where('role', User::ROLE_OPERATOR)->whereKey(ctype_digit($value) ? (int) $value : 0)->firstOrFail());

// Coupons are addressed by their code, which is upper-case and limited to letters, digits, - and _.
Route::bind('coupon', fn (string $value) => Promotion::where('code', strtoupper($value))->firstOrFail());

Route::prefix('owner')->name('owner.')->group(function () {
    Route::middleware('guest:owner')->group(function () {
        Route::get('/login', [LoginController::class, 'show'])->name('login');
        Route::post('/login', [LoginController::class, 'store'])->middleware('throttle:login')->name('login.store');
        Route::get('/mfa', [StaffMfaController::class, 'challenge'])->defaults('staff_guard', 'owner')->name('mfa.challenge');
        Route::post('/mfa', [StaffMfaController::class, 'verify'])->defaults('staff_guard', 'owner')->middleware('throttle:staff-mfa')->name('mfa.verify');
        Route::get('/mfa/setup', [StaffMfaController::class, 'setup'])->defaults('staff_guard', 'owner')->name('mfa.setup');
        Route::post('/mfa/setup', [StaffMfaController::class, 'storeSetup'])->defaults('staff_guard', 'owner')->middleware('throttle:staff-mfa')->name('mfa.setup.store');
    });

    Route::post('/logout', [LoginController::class, 'destroy'])->middleware('auth:owner')->name('logout');

    // Brand icons of the notifications web app: nothing private, fetched by iOS without a session. Gated by the release surface only.
    Route::get('/notifications/icons/{file}', [OwnerPwaController::class, 'icon'])->where('file', 'icon-(?:180|192|512)\.png')->name('notifications.icon');

    Route::middleware(['auth:owner', 'owner'])->group(function () {
        Route::get('/mfa/recovery-codes', [StaffMfaController::class, 'recovery'])->defaults('staff_guard', 'owner')->name('mfa.recovery');
        Route::get('/', DashboardController::class)->middleware('can:owner.dashboard.view')->name('dashboard');

        Route::get('/customers', [CustomerController::class, 'index'])->middleware('can:owner.customers.view')->name('customers.index');
        Route::get('/customers/{customer}', [CustomerController::class, 'show'])->middleware('can:owner.customers.view')->name('customers.show');
        Route::put('/customers/{customer}', [CustomerController::class, 'update'])->middleware(['can:owner.customers.manage', 'throttle:owner-sensitive'])->name('customers.update');
        Route::get('/withdrawals', [WithdrawalStatementController::class, 'index'])->middleware('can:owner.customers.view')->name('withdrawals.index');
        Route::get('/vat-verifications', [OwnerVatVerificationController::class, 'index'])->middleware('can:owner.customers.view')->name('vat-verifications.index');
        Route::post('/customers/{customer}/vat-verification/recheck', [OwnerVatVerificationController::class, 'recheck'])->middleware(['can:owner.customers.manage', 'throttle:owner-vies'])->name('customers.vat-verification.recheck');
        Route::post('/vat-verifications/{verification}/resolve', [OwnerVatVerificationController::class, 'resolve'])->middleware(['can:owner.customers.manage', 'throttle:owner-sensitive'])->name('vat-verifications.resolve');

        // PROBONO, an internal plan the owner assigns (docs/PROBONO.md). The plan is fixed server-side.
        Route::post('/customers/{customer}/internal-plans', [InternalPlanController::class, 'store'])->middleware(['can:owner.plans.assign', 'throttle:owner-sensitive'])->name('customers.internal-plans.store');
        Route::put('/customers/{customer}/internal-plans/{subscription}', [InternalPlanController::class, 'update'])->scopeBindings()->middleware(['can:owner.plans.assign', 'throttle:owner-sensitive'])->name('customers.internal-plans.update');
        Route::post('/customers/{customer}/internal-plans/{subscription}/end', [InternalPlanController::class, 'end'])->scopeBindings()->middleware(['can:owner.plans.assign', 'throttle:owner-sensitive'])->name('customers.internal-plans.end');

        Route::get('/websites', [WebsiteController::class, 'index'])->middleware('can:owner.websites.view')->name('websites.index');
        Route::get('/websites/{website}', [WebsiteController::class, 'show'])->middleware('can:owner.websites.view')->name('websites.show');
        Route::get('/backup-policies', [BackupRetentionPolicyController::class, 'index'])->middleware('can:owner.backup_policies.manage')->name('backup-policies.index');
        Route::post('/backup-policies/{subscription}/preview', [BackupRetentionPolicyController::class, 'preview'])->middleware(['can:owner.backup_policies.manage', 'throttle:owner-sensitive'])->name('backup-policies.preview');
        Route::get('/backup-policies/previews/{preview}', [BackupRetentionPolicyController::class, 'showPreview'])->middleware('can:owner.backup_policies.manage')->name('backup-policies.previews.show');
        Route::post('/backup-policies/previews/{preview}/confirm', [BackupRetentionPolicyController::class, 'confirm'])->middleware(['can:owner.backup_policies.manage', 'throttle:owner-sensitive'])->name('backup-policies.confirm');
        Route::get('/websites/{website}/connector-package', [WebsiteController::class, 'connectorPackage'])->middleware('can:owner.websites.operate')->name('websites.connector-package');
        Route::post('/websites/{website}/pairing-code', [WebsiteController::class, 'pairingCode'])->middleware(['can:owner.websites.operate', 'throttle:owner-sensitive'])->name('websites.pairing-code');
        // Through BackupService and SecurityScanService, exactly as in the operator console.
        Route::post('/websites/{website}/backups', [WebsiteController::class, 'backup'])->middleware(['can:owner.websites.operate', 'throttle:owner-external'])->name('websites.backups.store');
        Route::post('/websites/{website}/security-scans', [WebsiteController::class, 'scan'])->middleware(['can:owner.websites.operate', 'throttle:owner-external'])->name('websites.security-scans.store');

        Route::get('/operators', [OperatorController::class, 'index'])->middleware('can:owner.operators.manage')->name('operators.index');
        Route::post('/operators', [OperatorController::class, 'store'])->middleware(['can:owner.operators.manage', 'throttle:staff-invitation'])->name('operators.store');
        Route::get('/operators/{operatorUser}', [OperatorController::class, 'show'])->middleware('can:owner.operators.manage')->name('operators.show');
        Route::put('/operators/{operatorUser}/permissions', [OperatorController::class, 'permissions'])->middleware(['can:owner.operators.manage', 'throttle:owner-sensitive'])->name('operators.permissions');
        Route::post('/operators/{operatorUser}/disable', [OperatorController::class, 'disable'])->middleware(['can:owner.operators.manage', 'throttle:owner-sensitive'])->name('operators.disable');
        Route::post('/operators/{operatorUser}/enable', [OperatorController::class, 'enable'])->middleware(['can:owner.operators.manage', 'throttle:owner-sensitive'])->name('operators.enable');
        Route::post('/operators/{operatorUser}/invitation', [OperatorController::class, 'resendInvitation'])->middleware(['can:owner.operators.manage', 'throttle:staff-invitation'])->name('operators.invitation');

        Route::get('/pricing', [PricingController::class, 'index'])->middleware('can:owner.pricing.manage')->name('pricing.index');
        Route::post('/pricing/verify-stripe', [PricingController::class, 'verifyStripe'])->middleware(['can:owner.pricing.manage', 'throttle:owner-external'])->name('pricing.verify');
        Route::get('/pricing/prices/{price}', [PricingController::class, 'edit'])->middleware('can:owner.pricing.manage')->name('pricing.prices.edit');
        Route::put('/pricing/prices/{price}', [PricingController::class, 'update'])->middleware(['can:owner.pricing.manage', 'throttle:owner-sensitive'])->name('pricing.prices.update');
        Route::post('/pricing/prices/{price}/publish', [PricingController::class, 'publish'])->middleware(['can:owner.pricing.manage', 'throttle:owner-sensitive', 'throttle:owner-external'])->name('pricing.prices.publish');
        Route::post('/pricing/prices/{price}/discard', [PricingController::class, 'discard'])->middleware(['can:owner.pricing.manage', 'throttle:owner-sensitive'])->name('pricing.prices.discard');

        // Stripe Catalogue (docs/STRIPE_CATALOGUE.md): dry-run preview first; changing Stripe needs an approved, stored plan.
        Route::get('/pricing/stripe-catalogue', [StripeCatalogueController::class, 'index'])->middleware('can:owner.pricing.manage')->name('pricing.stripe-catalogue.index');
        Route::post('/pricing/stripe-catalogue/preview', [StripeCatalogueController::class, 'preview'])->middleware(['can:owner.pricing.manage', 'throttle:owner-external'])->name('pricing.stripe-catalogue.preview');
        Route::post('/pricing/stripe-catalogue/products/{productType}', [StripeCatalogueController::class, 'mapProduct'])->middleware(['can:owner.pricing.manage', 'throttle:owner-sensitive', 'throttle:owner-external'])->name('pricing.stripe-catalogue.products.map');
        Route::post('/pricing/stripe-catalogue/prices/{priceKey}', [StripeCatalogueController::class, 'mapPrice'])->middleware(['can:owner.pricing.manage', 'throttle:owner-sensitive', 'throttle:owner-external'])->name('pricing.stripe-catalogue.prices.map');
        Route::get('/pricing/stripe-catalogue/{operation}', [StripeCatalogueController::class, 'show'])->middleware('can:owner.pricing.manage')->name('pricing.stripe-catalogue.show');
        Route::post('/pricing/stripe-catalogue/{operation}/apply', [StripeCatalogueController::class, 'apply'])->middleware(['can:owner.pricing.manage', 'throttle:owner-sensitive', 'throttle:owner-external'])->name('pricing.stripe-catalogue.apply');

        // Coupons (docs/COUPONS.md): the one coupon engine, managed here.
        Route::get('/coupons', [CouponController::class, 'index'])->middleware('can:owner.coupons.manage')->name('coupons.index');
        Route::get('/coupons/create', [CouponController::class, 'create'])->middleware('can:owner.coupons.manage')->name('coupons.create');
        Route::post('/coupons', [CouponController::class, 'store'])->middleware(['can:owner.coupons.manage', 'throttle:owner-sensitive', 'throttle:owner-coupons'])->name('coupons.store');
        Route::get('/coupons/{coupon}', [CouponController::class, 'show'])->middleware('can:owner.coupons.manage')->name('coupons.show');
        Route::put('/coupons/{coupon}', [CouponController::class, 'update'])->middleware(['can:owner.coupons.manage', 'throttle:owner-sensitive'])->name('coupons.update');
        Route::post('/coupons/{coupon}/activate', [CouponController::class, 'activate'])->middleware(['can:owner.coupons.manage', 'throttle:owner-sensitive', 'throttle:owner-coupons'])->name('coupons.activate');
        Route::post('/coupons/{coupon}/deactivate', [CouponController::class, 'deactivate'])->middleware(['can:owner.coupons.manage', 'throttle:owner-sensitive', 'throttle:owner-coupons'])->name('coupons.deactivate');
        Route::delete('/coupons/{coupon}', [CouponController::class, 'destroy'])->middleware(['can:owner.coupons.manage', 'throttle:owner-sensitive', 'throttle:owner-coupons'])->name('coupons.destroy');

        // Custom security recovery offers (docs/RECOVERY_OFFERS.md). One-time payment, confirmed by webhook.
        Route::get('/offers', [RecoveryOfferController::class, 'index'])->middleware('can:owner.offers.manage')->name('offers.index');
        Route::get('/offers/create', [RecoveryOfferController::class, 'create'])->middleware('can:owner.offers.manage')->name('offers.create');
        Route::post('/offers', [RecoveryOfferController::class, 'store'])->middleware(['can:owner.offers.manage', 'throttle:owner-sensitive'])->name('offers.store');
        Route::get('/offers/{offer}', [RecoveryOfferController::class, 'show'])->middleware('can:owner.offers.manage')->name('offers.show');
        Route::put('/offers/{offer}', [RecoveryOfferController::class, 'update'])->middleware(['can:owner.offers.manage', 'throttle:owner-sensitive'])->name('offers.update');
        Route::post('/offers/{offer}/send', [RecoveryOfferController::class, 'send'])->middleware(['can:owner.offers.manage', 'throttle:owner-sensitive'])->name('offers.send');
        Route::post('/offers/{offer}/cancel', [RecoveryOfferController::class, 'cancel'])->middleware(['can:owner.offers.manage', 'throttle:owner-sensitive', 'throttle:owner-external'])->name('offers.cancel');
        Route::post('/offers/{offer}/complete', [RecoveryOfferController::class, 'complete'])->middleware(['can:owner.offers.manage', 'throttle:owner-sensitive'])->name('offers.complete');

        // Homepage, site and plan wording. SEO sections are edited under /owner/seo.
        Route::get('/content', [ContentController::class, 'index'])->middleware('can:owner.content.manage')->name('content.index');
        Route::get('/content/{section}/{locale}', [ContentController::class, 'edit'])->middleware('can:owner.content.manage')->name('content.edit');
        Route::put('/content/{section}/{locale}', [ContentController::class, 'update'])->middleware(['can:owner.content.manage', 'throttle:owner-sensitive'])->name('content.update');
        Route::post('/content/{section}/{locale}/unpublish', [ContentController::class, 'unpublish'])->middleware(['can:owner.content.manage', 'throttle:owner-sensitive'])->name('content.unpublish');
        Route::post('/content/{section}/{locale}/discard', [ContentController::class, 'discard'])->middleware(['can:owner.content.manage', 'throttle:owner-sensitive'])->name('content.discard');
        // Drafts: owner sign-in and a short-lived signed link, never public.
        Route::get('/preview/{locale}', [ContentController::class, 'preview'])->middleware(['can:owner.content.manage', 'signed'])->name('content.preview');

        Route::get('/seo', SeoController::class)->middleware('can:owner.seo.manage')->name('seo.index');
        Route::get('/seo/{section}/{locale}', [ContentController::class, 'edit'])->middleware('can:owner.seo.manage')->name('seo.edit');
        Route::put('/seo/{section}/{locale}', [ContentController::class, 'update'])->middleware(['can:owner.seo.manage', 'throttle:owner-sensitive'])->name('seo.update');
        Route::post('/seo/{section}/{locale}/unpublish', [ContentController::class, 'unpublish'])->middleware(['can:owner.seo.manage', 'throttle:owner-sensitive'])->name('seo.unpublish');
        Route::post('/seo/{section}/{locale}/discard', [ContentController::class, 'discard'])->middleware(['can:owner.seo.manage', 'throttle:owner-sensitive'])->name('seo.discard');

        Route::get('/system', SystemController::class)->middleware('can:owner.system.view')->name('system');
        Route::get('/system/platform-updates', [PlatformUpdatesController::class, 'index'])->middleware('can:owner.system.view')->name('platform-updates.index');
        Route::get('/system/platform-updates/advisories/{advisory}', [PlatformUpdatesController::class, 'show'])->middleware('can:owner.system.view')->name('platform-updates.advisory');
        Route::post('/system/platform-updates/check', [PlatformUpdatesController::class, 'check'])->middleware(['can:owner.system.view', 'throttle:owner-external'])->name('platform-updates.check');
        Route::get('/privacy-requests', [PrivacyRequestController::class, 'index'])->middleware('can:owner.privacy.requests.view')->name('privacy-requests.index');
        Route::get('/privacy-requests/closure', [PrivacyClosureController::class, 'create'])->middleware('can:owner.privacy.requests.manage')->name('privacy-requests.closure');
        Route::post('/privacy-requests/closure/preview', [PrivacyClosureController::class, 'preview'])->middleware(['can:owner.privacy.requests.manage', 'throttle:owner-sensitive'])->name('privacy-requests.closure.preview');
        Route::post('/privacy-requests/closure', [PrivacyClosureController::class, 'store'])->middleware(['can:owner.privacy.requests.manage', 'throttle:owner-sensitive'])->name('privacy-requests.closure.store');
        Route::post('/privacy-requests/{privacyRequest}/transition', [PrivacyRequestController::class, 'transition'])->middleware(['can:owner.privacy.requests.manage', 'throttle:owner-sensitive'])->name('privacy-requests.transition');
        Route::post('/privacy-requests/{privacyRequest}/restrict-account-access', [PrivacyRequestController::class, 'restrictAccountAccess'])->middleware(['can:owner.privacy.requests.manage', 'throttle:owner-sensitive'])->name('privacy-requests.restrict-account-access');
        Route::post('/privacy-requests/{privacyRequest}/restore-account-access', [PrivacyRequestController::class, 'restoreAccountAccess'])->middleware(['can:owner.privacy.requests.manage', 'throttle:owner-sensitive'])->name('privacy-requests.restore-account-access');
        Route::post('/privacy-requests/{privacyRequest}/exports/retry', [PrivacyRequestController::class, 'retryExport'])->middleware(['can:owner.privacy.requests.manage', 'throttle:owner-sensitive'])->name('privacy-requests.exports.retry');
        Route::post('/privacy-requests/{privacyRequest}/exports/revoke', [PrivacyRequestController::class, 'revokeExport'])->middleware(['can:owner.privacy.requests.manage', 'throttle:owner-sensitive'])->name('privacy-requests.exports.revoke');
        Route::post('/privacy-requests/{privacyRequest}/execution-plans', [PrivacyExecutionPlanController::class, 'create'])->middleware(['can:owner.privacy.requests.manage', 'throttle:owner-sensitive'])->name('privacy-execution-plans.create');
        Route::get('/privacy-requests/{privacyRequest}/execution-plans/{plan}', [PrivacyExecutionPlanController::class, 'show'])->middleware('can:owner.privacy.requests.view')->name('privacy-execution-plans.show');
        Route::post('/privacy-requests/{privacyRequest}/execution-plans/{plan}/approve', [PrivacyExecutionPlanController::class, 'approve'])->middleware(['can:owner.privacy.requests.manage', 'throttle:owner-sensitive'])->name('privacy-execution-plans.approve');
        Route::post('/privacy-requests/{privacyRequest}/execution-plans/{plan}/cancel', [PrivacyExecutionPlanController::class, 'cancel'])->middleware(['can:owner.privacy.requests.manage', 'throttle:owner-sensitive'])->name('privacy-execution-plans.cancel');
        Route::get('/privacy-requests/{privacyRequest}', [PrivacyRequestController::class, 'show'])->middleware('can:owner.privacy.requests.view')->name('privacy-requests.show');
        Route::get('/settings/privacy-retention', [PrivacyRetentionController::class, 'index'])->middleware('can:owner.settings.manage')->name('privacy-retention.index');
        Route::post('/settings/privacy-retention/{policyKey}/draft', [PrivacyRetentionController::class, 'draft'])->middleware(['can:owner.settings.manage', 'throttle:owner-sensitive'])->name('privacy-retention.draft');
        Route::post('/settings/privacy-retention/{policy}/preview', [PrivacyRetentionController::class, 'preview'])->middleware(['can:owner.settings.manage', 'throttle:owner-sensitive'])->name('privacy-retention.preview');
        Route::post('/settings/privacy-retention/{policy}/activate-reporting', [PrivacyRetentionController::class, 'activate'])->middleware(['can:owner.settings.manage', 'throttle:owner-sensitive'])->name('privacy-retention.activate');
        Route::get('/legal-documents', [LegalDocumentController::class, 'index'])->middleware('can:owner.settings.manage')->name('legal-documents.index');
        Route::post('/legal-documents', [LegalDocumentController::class, 'store'])->middleware(['can:owner.settings.manage', 'throttle:owner-sensitive'])->name('legal-documents.store');
        Route::get('/legal-documents/{legalDocument}/edit', [LegalDocumentController::class, 'edit'])->middleware('can:owner.settings.manage')->name('legal-documents.edit');
        Route::put('/legal-documents/{legalDocument}', [LegalDocumentController::class, 'update'])->middleware(['can:owner.settings.manage', 'throttle:owner-sensitive'])->name('legal-documents.update');
        Route::post('/legal-documents/{legalDocument}/approve', [LegalDocumentController::class, 'approve'])->middleware(['can:owner.settings.manage', 'throttle:owner-sensitive'])->name('legal-documents.approve');
        Route::post('/legal-documents/{legalDocument}/publish', [LegalDocumentController::class, 'publish'])->middleware(['can:owner.settings.manage', 'throttle:owner-sensitive'])->name('legal-documents.publish');
        Route::post('/legal-documents/{legalDocument}/retire', [LegalDocumentController::class, 'retire'])->middleware(['can:owner.settings.manage', 'throttle:owner-sensitive'])->name('legal-documents.retire');
        Route::get('/monitoring', [MonitoringController::class, 'index'])->middleware('can:owner.system.view')->name('monitoring.index');
        Route::post('/monitoring/maintenance', [MonitoringController::class, 'storeMaintenance'])->middleware(['can:owner.system.view', 'throttle:owner-sensitive'])->name('monitoring.maintenance.store');

        // The signed-in owner's own notification settings and push devices (docs/OWNER_NOTIFICATIONS.md).
        Route::prefix('notifications')->name('notifications.')->middleware('can:owner.system.view')->group(function () {
            Route::get('/settings', [NotificationSettingsController::class, 'show'])->name('settings.show');
            Route::put('/settings', [NotificationSettingsController::class, 'update'])->middleware('throttle:owner-sensitive')->name('settings.update');
            Route::post('/push-subscriptions', [NotificationSettingsController::class, 'storeSubscription'])->middleware('throttle:owner-sensitive')->name('push-subscriptions.store');
            // POST, not DELETE: the production release registry only knows POST and the form-override PUT.
            Route::post('/push-subscriptions/{subscription}/remove', [NotificationSettingsController::class, 'destroySubscription'])->middleware('throttle:owner-sensitive')->name('push-subscriptions.destroy');
            Route::get('/alerts', [OwnerPwaController::class, 'alerts'])->name('alerts');
            Route::get('/preferences', [OwnerPwaController::class, 'preferences'])->name('preferences');
            Route::get('/manifest.webmanifest', [OwnerPwaController::class, 'manifest'])->name('manifest');
            Route::get('/sw.js', [OwnerPwaController::class, 'serviceWorker'])->name('service-worker');
            Route::post('/push-test', [NotificationSettingsController::class, 'sendTest'])->middleware('throttle:owner-sensitive')->name('push-test');
        });

        Route::prefix('infrastructure/platform-backups')->name('platform-backups.')->middleware('can:owner.platform_backups.manage')->group(function () {
            Route::get('/', [PlatformBackupsController::class, 'index'])->name('index');
            Route::put('/settings', [PlatformBackupsController::class, 'update'])->middleware('throttle:owner-sensitive')->name('settings.update');
            Route::post('/run', [PlatformBackupsController::class, 'run'])->middleware(['throttle:owner-sensitive', 'throttle:owner-platform-backup'])->name('run');
            Route::post('/test-connection', [PlatformBackupsController::class, 'testConnection'])->middleware(['throttle:owner-sensitive', 'throttle:owner-platform-s3-probe'])->name('test-connection');
        });

        // The controller validates the explicit section allowlist after auth so
        // invalid section probes cannot bypass the Owner login redirect.
        Route::get('/settings/{section?}', [OwnerSettingsController::class, 'show'])->middleware('can:owner.settings.manage')->name('settings.index');
        Route::put('/settings/{section}', [OwnerSettingsController::class, 'update'])->middleware(['can:owner.settings.manage', 'throttle:owner-sensitive'])->name('settings.update');
        Route::post('/settings/billing-tax/seller-profiles', [SellerTaxProfileController::class, 'store'])->middleware(['can:owner.settings.manage', 'throttle:owner-sensitive'])->name('settings.seller-profiles.store');
        Route::post('/settings/mail/test', [OwnerSettingsController::class, 'sendTest'])->middleware(['can:owner.settings.manage', 'throttle:owner-settings-mail'])->name('settings.mail.test');

        Route::get('/integrations', [IntegrationCredentialController::class, 'index'])->middleware('can:owner.integrations.manage')->name('integrations.index');
        Route::post('/integrations', [IntegrationCredentialController::class, 'store'])->middleware(['can:owner.integrations.manage', 'throttle:owner-sensitive'])->name('integrations.store');
        Route::delete('/integrations/{id}', [IntegrationCredentialController::class, 'destroy'])->middleware(['can:owner.integrations.manage', 'throttle:owner-sensitive'])->name('integrations.destroy');
        Route::post('/integrations/ai/{provider}/health', [AiProviderHealthController::class, 'check'])
            ->whereIn('provider', ['openai', 'anthropic', 'google_gemini'])
            ->middleware(['can:owner.integrations.manage', 'throttle:owner-ai-health'])
            ->name('integrations.ai.health');

        Route::get('/billing/invoice-intents', [InvoiceIntentController::class, 'index'])->middleware('can:owner.billing.invoices.view')->name('billing.invoice-intents.index');
        Route::get('/billing/invoice-intents/{invoiceIntent}', [InvoiceIntentController::class, 'show'])->middleware('can:owner.billing.invoices.view')->name('billing.invoice-intents.show');
        Route::post('/billing/invoice-intents/{invoiceIntent}/tax-review', [InvoiceIntentTaxReviewController::class, 'store'])->middleware(['can:owner.billing.invoices.view', 'throttle:owner-sensitive'])->name('billing.invoice-intents.tax-review');
        Route::post('/billing/invoice-intents/{invoiceIntent}/tax-review/{taxReview}/approve', [InvoiceIntentTaxReviewController::class, 'approve'])->middleware(['can:owner.billing.invoices.view', 'throttle:owner-sensitive'])->name('billing.invoice-intents.tax-review.approve');
        Route::post('/billing/invoice-intents/{invoiceIntent}/local-dry-run', [InvoiceIntentController::class, 'runLocalDryRun'])->middleware(['can:owner.billing.invoices.view', 'throttle:owner-sensitive'])->name('billing.invoice-intents.local-dry-run');
        Route::post('/billing/invoice-intents/{invoiceIntent}/refresh-tax-snapshot', [InvoiceIntentController::class, 'refreshTaxSnapshot'])->middleware(['can:owner.billing.invoices.view', 'throttle:owner-sensitive'])->name('billing.invoice-intents.refresh-tax-snapshot');
        Route::post('/billing/invoice-intents/{invoiceIntent}/reconcile', [InvoiceIntentController::class, 'reconcile'])->middleware(['can:owner.billing.invoices.view', 'throttle:owner-sensitive'])->name('billing.invoice-intents.reconcile');
        // What the hand-made invoice of each payment must say, and the monthly list of EU sales (docs/INVOICE_DATA.md).
        Route::get('/billing/invoice-data', [InvoiceDataController::class, 'index'])->middleware('can:owner.billing.invoices.view')->name('billing.invoice-data.index');
        Route::get('/billing/eu-sales', [InvoiceDataController::class, 'euSales'])->middleware('can:owner.billing.invoices.view')->name('billing.eu-sales.index');
        Route::post('/billing/invoice-data/{note}/decision', [InvoiceDataController::class, 'decide'])->middleware(['can:owner.billing.invoices.view', 'throttle:owner-sensitive'])->name('billing.invoice-data.decide');
        Route::post('/billing/invoice-data/{note}/recheck', [InvoiceDataController::class, 'recheck'])->middleware(['can:owner.billing.invoices.view', 'throttle:owner-vies'])->name('billing.invoice-data.recheck');
        Route::post('/billing/invoice-data/{note}/invoice', [InvoiceDataController::class, 'record'])->middleware(['can:owner.billing.invoices.view', 'throttle:owner-sensitive'])->name('billing.invoice-data.record');
        // Income of the year against the tax limits (docs/REVENUE_WATCH.md).
        Route::get('/billing/revenue-watch', RevenueWatchController::class)->middleware('can:owner.billing.invoices.view')->name('billing.revenue-watch');
        // Refund and dispute markers (docs/BILLING_RECONCILIATION_MARKERS.md): visibility and a human workflow only.
        Route::get('/billing/markers', [BillingMarkerController::class, 'index'])->middleware('can:owner.billing.invoices.view')->name('billing.markers.index');
        Route::post('/billing/markers/{marker}/acknowledge', [BillingMarkerController::class, 'acknowledge'])->middleware(['can:owner.billing.invoices.view', 'throttle:owner-sensitive'])->name('billing.markers.acknowledge');
        Route::post('/billing/markers/{marker}/resolve', [BillingMarkerController::class, 'resolve'])->middleware(['can:owner.billing.invoices.view', 'throttle:owner-sensitive'])->name('billing.markers.resolve');
        Route::get('/billing/m11-lifecycle-validation', [M11LifecycleValidationController::class, 'index'])->middleware('can:owner.billing.lifecycle_validation.manage')->name('billing.m11-lifecycle-validation.index');
        Route::post('/billing/m11-lifecycle-validation', [M11LifecycleValidationController::class, 'run'])->middleware(['can:owner.billing.lifecycle_validation.manage', 'throttle:owner-sensitive'])->name('billing.m11-lifecycle-validation.run');
        Route::get('/billing/synthetic-szamlazz-test', [SyntheticSzamlazzTestController::class, 'index'])->middleware('can:owner.billing.synthetic_tests.manage')->name('billing.synthetic-szamlazz-test.index');
        Route::post('/billing/synthetic-szamlazz-test', [SyntheticSzamlazzTestController::class, 'store'])->middleware(['can:owner.billing.synthetic_tests.manage', 'throttle:owner-external'])->name('billing.synthetic-szamlazz-test.store');
        Route::post('/billing/synthetic-szamlazz-test/{run}/submit', [SyntheticSzamlazzTestController::class, 'submit'])->middleware(['can:owner.billing.synthetic_tests.manage', 'throttle:owner-external'])->name('billing.synthetic-szamlazz-test.submit');
        Route::post('/billing/synthetic-szamlazz-test/{run}/cancel', [SyntheticSzamlazzTestController::class, 'cancel'])->middleware(['can:owner.billing.synthetic_tests.manage', 'throttle:owner-sensitive'])->name('billing.synthetic-szamlazz-test.cancel');
        Route::post('/billing/synthetic-szamlazz-test/{run}/reconcile', [SyntheticSzamlazzTestController::class, 'reconcile'])->middleware(['can:owner.billing.synthetic_tests.manage', 'throttle:owner-external'])->name('billing.synthetic-szamlazz-test.reconcile');
        Route::get('/billing/synthetic-szamlazz-test/{run}/pdf', [SyntheticSzamlazzTestController::class, 'downloadPdf'])->middleware('can:owner.billing.synthetic_tests.manage')->name('billing.synthetic-szamlazz-test.pdf');

        Route::prefix('dns/cloudflare')->name('dns.cloudflare.')->middleware('can:owner.dns.manage')->group(function () {
            Route::get('/', [CloudflareDnsController::class, 'index'])->middleware('throttle:owner-external')->name('index');
            Route::get('/zones/{zone}', [CloudflareDnsController::class, 'zone'])->middleware('throttle:owner-external')->name('zone');
            Route::get('/infrastructure', [CloudflareDnsController::class, 'infrastructure'])->middleware('throttle:owner-external')->name('infrastructure');
            Route::post('/infrastructure/plan', [CloudflareDnsController::class, 'planInfrastructure'])->middleware(['throttle:owner-sensitive', 'throttle:owner-external'])->name('infrastructure.plan');
            Route::post('/infrastructure/apply', [CloudflareDnsController::class, 'applyInfrastructure'])->middleware(['throttle:owner-sensitive', 'throttle:owner-external'])->name('infrastructure.apply');
            Route::post('/records/plan', [CloudflareDnsController::class, 'planEnsure'])->middleware(['throttle:owner-sensitive', 'throttle:owner-external'])->name('records.plan');
            Route::post('/records/apply', [CloudflareDnsController::class, 'applyEnsure'])->middleware(['throttle:owner-sensitive', 'throttle:owner-external'])->name('records.apply');
            Route::post('/records/delete/plan', [CloudflareDnsController::class, 'planDelete'])->middleware(['throttle:owner-sensitive', 'throttle:owner-external'])->name('records.delete.plan');
            Route::post('/records/delete/apply', [CloudflareDnsController::class, 'applyDelete'])->middleware(['throttle:owner-sensitive', 'throttle:owner-external'])->name('records.delete.apply');
        });
    });
});
