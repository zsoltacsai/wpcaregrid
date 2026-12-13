<?php

use App\Http\Controllers\Auth\StaffMfaController;
use App\Http\Controllers\Operator\ActivityController;
use App\Http\Controllers\Operator\AdminAccessController;
use App\Http\Controllers\Operator\BackupController;
use App\Http\Controllers\Operator\BackupDownloadController;
use App\Http\Controllers\Operator\DashboardController;
use App\Http\Controllers\Operator\LoginController;
use App\Http\Controllers\Operator\MonitoringController;
use App\Http\Controllers\Operator\SecurityController;
use App\Http\Controllers\Operator\SecurityFindingController;
use App\Http\Controllers\Operator\SecurityIncidentController;
use App\Http\Controllers\Operator\UpdateController;
use App\Http\Controllers\Operator\WebsiteController;
use Illuminate\Support\Facades\Route;

/*
| Internal operator console (docs/OPERATOR_CONSOLE.md). Its own guard and
| login; customers are never authenticated here. Every route below the login
| needs the operator role (middleware "operator") and names the explicit
| permission it requires (can:operator.*); a test checks that none is missing.
*/
Route::prefix('operator')->name('operator.')->group(function () {
    Route::middleware('guest:operator')->group(function () {
        Route::get('/login', [LoginController::class, 'show'])->name('login');
        Route::post('/login', [LoginController::class, 'store'])->middleware('throttle:login')->name('login.store');
        Route::get('/mfa', [StaffMfaController::class, 'challenge'])->defaults('staff_guard', 'operator')->name('mfa.challenge');
        Route::post('/mfa', [StaffMfaController::class, 'verify'])->defaults('staff_guard', 'operator')->middleware('throttle:staff-mfa')->name('mfa.verify');
        Route::get('/mfa/setup', [StaffMfaController::class, 'setup'])->defaults('staff_guard', 'operator')->name('mfa.setup');
        Route::post('/mfa/setup', [StaffMfaController::class, 'storeSetup'])->defaults('staff_guard', 'operator')->middleware('throttle:staff-mfa')->name('mfa.setup.store');
    });

    Route::post('/logout', [LoginController::class, 'destroy'])->middleware('auth:operator')->name('logout');

    Route::middleware(['auth:operator', 'operator'])->group(function () {
        Route::get('/mfa/recovery-codes', [StaffMfaController::class, 'recovery'])->defaults('staff_guard', 'operator')->name('mfa.recovery');
        Route::get('/', DashboardController::class)->middleware('can:operator.websites.view')->name('dashboard');

        Route::get('/websites', [WebsiteController::class, 'index'])->middleware('can:operator.websites.view')->name('websites.index');
        Route::get('/websites/{website}', [WebsiteController::class, 'show'])->middleware('can:operator.websites.view')->name('websites.show');
        Route::post('/websites/{website}/compatibility-check', [WebsiteController::class, 'requestCompatibilityCheck'])->middleware(['can:operator.websites.view', 'throttle:operator-action'])->name('websites.compatibility-check');
        Route::get('/websites/{website}/monitoring', [MonitoringController::class, 'website'])->middleware('can:operator.websites.view')->name('websites.monitoring');
        Route::post('/websites/{website}/pairing-code', [WebsiteController::class, 'pairingCode'])->middleware(['can:operator.websites.manage', 'throttle:operator-connector'])->name('websites.pairing-code');
        Route::post('/websites/{website}/disconnect', [WebsiteController::class, 'disconnect'])->middleware(['can:operator.websites.manage', 'throttle:operator-connector'])->name('websites.disconnect');

        Route::post('/websites/{website}/updates', [UpdateController::class, 'store'])->middleware(['can:operator.updates.run', 'throttle:operator-update'])->name('websites.updates.store');
        Route::post('/websites/{website}/updates/{job}/verification', [UpdateController::class, 'verify'])->where('job', '[0-9a-fA-F-]{36}')->middleware(['can:operator.updates.run', 'throttle:operator-update'])->name('websites.updates.verification');
        Route::post('/websites/{website}/updates/{job}/close-unknown', [UpdateController::class, 'closeUnknown'])->where('job', '[0-9a-fA-F-]{36}')->middleware(['can:operator.updates.run', 'throttle:operator-update'])->name('websites.updates.close-unknown');

        Route::post('/websites/{website}/backups', [BackupController::class, 'store'])->middleware(['can:operator.backups.run', 'throttle:operator-backup'])->name('websites.backups.store');
        Route::get('/websites/{website}/backups/{backup}/restore', [BackupController::class, 'restoreForm'])->scopeBindings()->middleware('can:operator.backups.restore')->name('websites.backups.restore');
        Route::post('/websites/{website}/backups/{backup}/restore', [BackupController::class, 'restore'])->scopeBindings()->middleware(['can:operator.backups.restore', 'throttle:operator-restore'])->name('websites.backups.restore.store');

        // Internal support download of a stored backup object (docs/BACKUP_ENGINE.md). Only the three fixed object names exist (the controller answers 404 for any other name).
        Route::post('/websites/{website}/backups/{backup}/download/{object}', [BackupDownloadController::class, 'store'])->scopeBindings()->middleware(['can:operator.backups.download', 'throttle:operator-download'])->name('websites.backups.download');

        Route::post('/websites/{website}/admin-access', [AdminAccessController::class, 'maintenance'])->middleware(['can:operator.admin_access.request', 'throttle:admin-access'])->name('websites.admin-access.maintenance');
        Route::get('/websites/{website}/admin-access/full-admin', [AdminAccessController::class, 'confirmFullAdmin'])->middleware('can:operator.admin_access.full')->name('websites.admin-access.full-admin');
        Route::post('/websites/{website}/admin-access/full-admin', [AdminAccessController::class, 'fullAdmin'])->middleware(['can:operator.admin_access.full', 'throttle:admin-access', 'throttle:admin-access-full'])->name('websites.admin-access.full-admin.store');
        Route::post('/websites/{website}/admin-access/{adminAccessRequest}/revoke', [AdminAccessController::class, 'revoke'])->scopeBindings()->middleware(['can:operator.admin_access.request', 'throttle:operator-action'])->name('websites.admin-access.revoke');

        Route::get('/backups', [BackupController::class, 'index'])->middleware('can:operator.backups.view')->name('backups.index');
        Route::get('/security', SecurityController::class)->middleware('can:operator.security.view')->name('security.index');

        // Security & Malware Engine: every change goes through SecurityScanService,
        // FindingDecisions, RemediationService or IncidentService.
        Route::get('/websites/{website}/security', [SecurityFindingController::class, 'index'])->middleware('can:operator.security.view')->name('websites.security');
        Route::post('/websites/{website}/security/scans', [SecurityFindingController::class, 'scan'])->middleware(['can:operator.security.scan', 'throttle:operator-security'])->name('websites.security.scans.store');
        Route::post('/websites/{website}/security/scans/{securityScan}/cancel', [SecurityFindingController::class, 'cancel'])->scopeBindings()->middleware(['can:operator.security.scan', 'throttle:operator-action'])->name('websites.security.scans.cancel');
        // Group decision (false positive / ignored) of one allowed code; the server picks the findings (FindingDecisions::decideGroup).
        Route::post('/websites/{website}/security/triage', [SecurityFindingController::class, 'triage'])->middleware(['can:operator.security.manage', 'throttle:operator-action'])->name('websites.security.triage');
        Route::post('/websites/{website}/security/findings/{securityFinding}/status', [SecurityFindingController::class, 'decide'])->scopeBindings()->middleware(['can:operator.security.manage', 'throttle:operator-action'])->name('websites.security.findings.status');
        Route::post('/websites/{website}/security/findings/{securityFinding}/remediations', [SecurityFindingController::class, 'remediate'])->scopeBindings()->middleware(['can:operator.security.remediate', 'throttle:operator-remediate'])->name('websites.security.findings.remediate');
        Route::post('/websites/{website}/security/quarantines/{securityQuarantine}/restore', [SecurityFindingController::class, 'restoreQuarantine'])->scopeBindings()->middleware(['can:operator.security.remediate', 'throttle:operator-remediate'])->name('websites.security.quarantines.restore');
        Route::post('/websites/{website}/security/incidents', [SecurityIncidentController::class, 'store'])->middleware(['can:operator.security.manage', 'throttle:operator-action'])->name('websites.security.incidents.store');
        Route::get('/websites/{website}/security/incidents/{securityIncident}', [SecurityIncidentController::class, 'show'])->scopeBindings()->middleware('can:operator.security.view')->name('websites.security.incidents.show');
        Route::post('/websites/{website}/security/incidents/{securityIncident}/status', [SecurityIncidentController::class, 'status'])->scopeBindings()->middleware(['can:operator.security.manage', 'throttle:operator-action'])->name('websites.security.incidents.status');
        Route::post('/websites/{website}/security/incidents/{securityIncident}/notes', [SecurityIncidentController::class, 'note'])->scopeBindings()->middleware(['can:operator.security.manage', 'throttle:operator-action'])->name('websites.security.incidents.notes');
        Route::post('/websites/{website}/security/incidents/{securityIncident}/backup', [SecurityIncidentController::class, 'backup'])->scopeBindings()->middleware(['can:operator.backups.run', 'throttle:operator-backup'])->name('websites.security.incidents.backup');
        Route::post('/websites/{website}/security/incidents/{securityIncident}/admin-access', [SecurityIncidentController::class, 'adminAccess'])->scopeBindings()->middleware(['can:operator.admin_access.request', 'throttle:admin-access'])->name('websites.security.incidents.admin-access');
        Route::get('/activity', ActivityController::class)->middleware('can:operator.audit.view')->name('activity.index');
    });
});
