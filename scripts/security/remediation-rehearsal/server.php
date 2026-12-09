<?php

declare(strict_types=1);

/**
 * Laravel-side helper for the isolated remediation rehearsal (docs/REMEDIATION_REHEARSAL.md).
 * Usage: php server.php <laravel-root> <mode> [args]. Prints one JSON line per mode.
 *
 * It only reads and seeds the throw-away SQLite database of the rehearsal Laravel copy. Every change the
 * rehearsal is about (scans, decisions, remediation, quarantine undo, backups, restore) is requested over
 * HTTPS through the real operator console by run-matrix.sh; this helper only seeds fixture identities,
 * reads state, and calls RemediationService directly for the refusal cases that have no console path.
 */

use App\Auth\StaffMfa;
use App\Auth\Totp;
use App\Connector\JobQueue;
use App\Connector\PairingCodes;
use App\Models\AdminAuditEvent;
use App\Models\Backup;
use App\Models\BackupRestore;
use App\Models\Customer;
use App\Models\SecurityFinding;
use App\Models\SecurityIncident;
use App\Models\SecurityQuarantine;
use App\Models\SecurityRemediation;
use App\Models\SecurityScan;
use App\Models\Subscription;
use App\Models\User;
use App\Models\Website;
use App\Models\WebsiteEvent;
use App\Models\WebsiteJob;
use App\Operator\Permission;
use App\Security\IncidentService;
use App\Security\RemediationService;
use App\Security\RemediationType;
use App\Security\SecurityRefused;
use App\SiteHealth\SiteHealth;
use Illuminate\Contracts\Console\Kernel;
use Illuminate\Support\Facades\DB;

$root = $argv[1] ?? '';
$mode = $argv[2] ?? '';
if (! is_file($root.'/bootstrap/app.php')) {
    fwrite(STDERR, "Usage: php server.php <laravel-root> <mode>\n");
    exit(2);
}
require $root.'/vendor/autoload.php';
$app = require $root.'/bootstrap/app.php';
$app->make(Kernel::class)->bootstrap();
if (! str_contains((string) config('database.connections.sqlite.database'), 'rehearsal') || config('database.default') !== 'sqlite' || ! app()->environment('testing')) {
    fwrite(STDERR, "Refusing to run: not the rehearsal SQLite database in the testing environment.\n");
    exit(2);
}
// Everything the fixture can write to or send through must be local: refuse (before any mode runs) when an inherited or
// misconfigured setting points backups, cache, queue, mail or sessions at a real target.
$fixtureRoot = dirname($root);
$local = [
    // 'local' inside the fixture, or unset/empty (row 5j blanks it on purpose to make the required backup fail); never a real driver.
    'backup storage' => [in_array(config('backup.storage'), [null, ''], true)
        || (config('backup.storage') === 'local' && str_starts_with((string) config('backup.providers.local.root'), $fixtureRoot.'/'))],
    'cache' => [in_array(config('cache.default'), ['file', 'array', 'database'], true)],
    'queue' => [in_array(config('queue.default'), ['sync', 'database'], true)],
    'mail' => [in_array(config('mail.default'), ['array', 'log'], true)],
    'session' => [in_array(config('session.driver'), ['file', 'array', 'database'], true)],
    'database' => [config('database.default') === 'sqlite'],
];
foreach ($local as $what => [$ok]) {
    if (! $ok) {
        fwrite(STDERR, "Refusing to run: the fixture's {$what} is not local (is a production or developer setting leaking in?).\n");
        exit(2);
    }
}

$out = static fn (array $v) => print json_encode($v, JSON_UNESCAPED_SLASHES).PHP_EOL;
$fixture = dirname($root);
$site = fn (): Website => Website::query()->where('url', 'https://localhost:8544')->firstOrFail();
$operator = fn (string $name): User => User::query()->where('email', "{$name}@operators.example.invalid")->firstOrFail();

if ($mode === 'seed') {
    // Tenant A owns the fixture site; tenant B exists only for the cross-tenant refusals.
    $make = function (string $tag, string $url) {
        $customer = Customer::factory()->withUser()->create(['email' => "rehearsal+{$tag}@customers.example.invalid"]);
        $subscription = Subscription::factory()->for($customer)->create([
            'stripe_customer_id' => "cus_rehearsal_{$tag}", 'stripe_subscription_id' => "sub_rehearsal_{$tag}",
            'stripe_price_id' => 'price_wordpress_secure_monthly', 'plan' => 'secure', 'amount' => 2899000,
        ]);

        return Website::factory()->for($customer)->create(['subscription_id' => $subscription->id, 'url' => $url]);
    };
    $a = $make('tenant-a', 'https://localhost:8544');
    $b = $make('tenant-b', 'https://tenant-b.example.invalid');

    // Operators: "remediator" holds security.remediate; "reviewer" holds every security permission except it.
    $secrets = [];
    $all = [Permission::WebsitesView, Permission::BackupsView, Permission::BackupsRun, Permission::BackupsRestore, Permission::SecurityView,
        Permission::SecurityScan, Permission::SecurityManage, Permission::AuditView];
    foreach (['remediator' => [...$all, Permission::SecurityRemediate], 'reviewer' => $all] as $name => $permissions) {
        $user = User::factory()->operator($permissions)->create(['email' => "{$name}@operators.example.invalid", 'name' => "Rehearsal {$name}",
            'password' => bcrypt($pw = bin2hex(random_bytes(12))), 'email_verified_at' => now()]);
        $secret = Totp::generateSecret();
        $fp = StaffMfa::passwordFingerprint($user->getAuthPassword());
        $enrolled = StaffMfa::enrol($user, $secret, Totp::code($secret, Totp::step(time())), $fp, StaffMfa::generation($user->id));
        if (! is_array($enrolled)) {
            fwrite(STDERR, "MFA enrolment failed for {$name}\n");
            exit(1);
        }
        $secrets[$name] = ['email' => $user->email, 'password' => $pw, 'totp_secret' => $secret];
    }
    // Fixture-only credentials, kept inside the rehearsal directory (0600), never printed.
    file_put_contents($fixture.'/operators.json', json_encode($secrets));
    chmod($fixture.'/operators.json', 0600);

    echo json_encode(['website_a' => $a->id, 'website_b' => $b->id]), PHP_EOL;
    echo app(PairingCodes::class)->issue($a, $a->customer->user), PHP_EOL;
    exit(0);
}

if ($mode === 'totp') {
    // A fresh TOTP code for an operator's fixture secret; waits for a step not used before (no replay).
    $secrets = json_decode((string) file_get_contents($fixture.'/operators.json'), true);
    $user = User::query()->where('email', $secrets[$argv[3]]['email'])->firstOrFail();
    $last = DB::table('staff_mfa_credentials')->where('user_id', $user->id)->value('last_used_step');
    while ($last !== null && Totp::step(time()) <= (int) $last) {
        sleep(1);
    }
    echo Totp::code($secrets[$argv[3]]['totp_secret'], Totp::step(time())), PHP_EOL;
    exit(0);
}

if ($mode === 'ids') {
    $w = $site();
    $out(['website' => $w->id, 'website_uuid' => $w->uuid, 'website_b_uuid' => Website::query()->where('url', 'https://tenant-b.example.invalid')->value('uuid'), 'website_b' => Website::query()->where('url', 'https://tenant-b.example.invalid')->value('id'),
        'customer' => $w->customer_id, 'connector' => $w->activeConnector?->id]);
    exit(0);
}

if ($mode === 'findings') {
    // Active findings (or all with "all"), newest first. Paths and hashes only; no file content ever reaches the server.
    $q = $site()->securityFindings()->latest('id');
    if (($argv[3] ?? '') !== 'all') {
        $q->active();
    }
    $out(['findings' => $q->get()->map(fn (SecurityFinding $f) => ['id' => $f->id, 'uuid' => $f->uuid, 'type' => $f->type->value, 'code' => $f->code,
        'severity' => $f->severity?->value ?? $f->severity, 'confidence' => $f->confidence?->value ?? $f->confidence, 'component' => $f->component,
        'path' => $f->path, 'sha256' => $f->sha256(), 'status' => $f->status->value])->values()->all()]);
    exit(0);
}

if ($mode === 'finding') {
    // One active finding by code and path.
    $f = $site()->securityFindings()->where('code', $argv[3])->where('path', $argv[4])->latest('id')->first();
    $out($f ? ['id' => $f->id, 'uuid' => $f->uuid, 'status' => $f->status->value, 'sha256' => $f->sha256(), 'component' => $f->component, 'severity' => $f->severity?->value ?? $f->severity] : ['id' => null]);
    exit(0);
}

if ($mode === 'scan') {
    $s = $site()->securityScans()->latest('id')->first();
    $out(['id' => $s?->id, 'type' => $s?->type?->value, 'status' => $s?->status?->value, 'coverage' => $s?->coverage, 'findings_reported' => $s?->findings_count ?? null, 'error' => $s?->error_code ?? null]);
    exit(0);
}

if ($mode === 'remediation') {
    $r = SecurityRemediation::query()->where('website_id', $site()->id)->latest('id')->first();
    $out($r ? ['id' => $r->id, 'uuid' => $r->uuid, 'type' => $r->type->value, 'status' => $r->status->value, 'error_code' => $r->error_code,
        'backup' => $r->backup ? ['uuid' => $r->backup->uuid, 'type' => $r->backup->type->value, 'status' => $r->backup->status->value, 'reason' => $r->backup->reason->value, 'verified_at' => $r->backup->verified_at?->toIso8601String()] : null,
        'before' => $r->before, 'after' => $r->after, 'job' => $r->job ? ['type' => $r->job->type->value, 'status' => $r->job->status->value, 'result_code' => $r->job->result_code] : null,
        'finding_status' => $r->finding?->refresh()->status->value, 'quarantine_id' => $r->quarantine_id, 'requested_by' => $r->requested_by] : ['id' => null]);
    exit(0);
}

if ($mode === 'remediation-count') {
    $out(['count' => SecurityRemediation::query()->where('website_id', $site()->id)->count()]);
    exit(0);
}

if ($mode === 'quarantines') {
    $out(['quarantines' => SecurityQuarantine::query()->where('website_id', $site()->id)->latest('id')->get()->map(fn ($q) => ['id' => $q->id, 'uuid' => $q->uuid,
        'path' => $q->original_path, 'sha256' => $q->sha256, 'status' => $q->status, 'permissions' => $q->original_permissions])->all()]);
    exit(0);
}

if ($mode === 'backups') {
    $out(['backups' => $site()->backups()->latest('id')->limit((int) ($argv[3] ?? 5))->get()->map(fn (Backup $b) => ['id' => $b->id, 'uuid' => $b->uuid, 'type' => $b->type->value,
        'reason' => $b->reason->value, 'status' => $b->status->value, 'error' => $b->error_code, 'verified_at' => $b->verified_at?->toIso8601String(),
        'objects' => $b->objects()->get()->map(fn ($o) => ['name' => $o->name, 'size' => $o->size, 'sha256' => $o->sha256])->all()])->all()]);
    exit(0);
}

if ($mode === 'backdate-backups') {
    // Make every verified backup of the site older than SECURITY_REMEDIATION_BACKUP_MAX_AGE (stale-backup refusal row).
    $n = $site()->backups()->whereNotNull('verified_at')->update(['verified_at' => now()->subMinutes((int) $argv[3])]);
    $out(['backdated' => $n, 'minutes' => (int) $argv[3]]);
    exit(0);
}

if ($mode === 'restore') {
    $r = BackupRestore::query()->where('website_id', $site()->id)->latest('id')->first();
    $out($r ? ['id' => $r->id, 'uuid' => $r->uuid, 'status' => $r->status->value, 'scope' => $r->scope->value, 'backup' => $r->backup?->uuid,
        'safety_backup' => $r->safetyBackup ? ['uuid' => $r->safetyBackup->uuid, 'status' => $r->safetyBackup->status->value] : null,
        'error_code' => $r->error_code, 'checks' => $r->checks ?? $r->post_checks ?? null] : ['id' => null]);
    exit(0);
}

if ($mode === 'jobs') {
    $out(['jobs' => WebsiteJob::query()->where('website_id', $site()->id)->latest('id')->limit((int) ($argv[3] ?? 8))->get()->map(fn (WebsiteJob $j) => ['id' => $j->id,
        'type' => $j->type->value, 'status' => $j->status->value, 'result_code' => $j->result_code, 'error' => $j->error['code'] ?? null])->all()]);
    exit(0);
}

if ($mode === 'pending-jobs') {
    $out(['pending' => WebsiteJob::query()->where('website_id', $site()->id)->whereIn('status', ['queued', 'delivered', 'running'])->count(),
        'queue' => DB::table('jobs')->count()]);
    exit(0);
}

if ($mode === 'health') {
    // The one Unified Site Health calculation (no parallel logic here), plus the last SITE_HEALTH job.
    $w = $site()->refresh();
    $report = app(SiteHealth::class)->for($w);
    $job = $w->jobs()->where('type', 'SITE_HEALTH')->latest('id')->first();
    $out(['overall' => $report->overall->value, 'dimensions' => collect($report->dimensions)->map(fn ($d) => $d->state->value)->all(),
        'last_site_health_job' => $job ? ['status' => $job->status->value, 'result_code' => $job->result_code, 'completed_at' => $job->completed_at?->toIso8601String()] : null]);
    exit(0);
}

if ($mode === 'audit') {
    // Website audit rows after an id (security.*, restore.*, backup.*): event, actor, links. No secrets are stored there.
    $after = (int) ($argv[3] ?? 0);
    $rows = WebsiteEvent::query()->where('website_id', (int) ($argv[4] ?? $site()->id))->where('id', '>', $after)->orderBy('id')->get();
    $out(['last_id' => (int) (WebsiteEvent::query()->max('id') ?? 0), 'events' => $rows->map(fn (WebsiteEvent $e) => array_filter(['id' => $e->id, 'event' => $e->event,
        'actor' => $e->actor, 'code' => $e->data['code'] ?? null, 'type' => $e->data['type'] ?? null, 'remediation' => isset($e->data['remediation']) ? substr((string) $e->data['remediation'], 0, 8) : null,
        'backup' => isset($e->data['backup_uuid']) ? substr((string) $e->data['backup_uuid'], 0, 8) : null], fn ($v) => $v !== null))->all()]);
    exit(0);
}

if ($mode === 'audit-last-id') {
    echo (int) (WebsiteEvent::query()->max('id') ?? 0), PHP_EOL;
    exit(0);
}

if ($mode === 'request') {
    // Service-level request (refusal rows without a console path): <operator> <finding-id> <type> [incident-id]
    $finding = SecurityFinding::query()->findOrFail((int) $argv[4]);
    $incident = isset($argv[6]) ? SecurityIncident::query()->findOrFail((int) $argv[6]) : null;
    try {
        $r = app(RemediationService::class)->request($finding, RemediationType::from($argv[5]), $operator($argv[3]), $incident);
        $out(['refused' => null, 'status' => $r->status->value, 'uuid' => $r->uuid]);
    } catch (SecurityRefused $e) {
        $out(['refused' => $e->errorCode]);
    }
    exit(0);
}

if ($mode === 'tenant-b-finding') {
    // A confirmed suspicious-file finding on tenant B's website (seeded record; tenant B has no Connector).
    $b = Website::query()->where('url', 'https://tenant-b.example.invalid')->firstOrFail();
    $scan = SecurityScan::query()->create(['website_id' => $b->id, 'type' => 'malware', 'status' => 'completed', 'requested_by' => 'rehearsal', 'scanner_version' => 'rehearsal']);
    $f = $b->securityFindings()->create(['first_scan_id' => $scan->id, 'last_scan_id' => $scan->id, 'type' => 'suspicious_file', 'code' => 'UPLOADS_EXECUTABLE_FILE',
        'title' => 'PHP file in the uploads folder', 'severity' => 'high', 'confidence' => 'medium', 'component' => 'uploads', 'path' => 'wp-content/uploads/tenant-b.php',
        'fingerprint' => sha1('tenant-b'), 'evidence' => ['sha256' => str_repeat('b', 64), 'size' => 10], 'status' => 'confirmed',
        'first_seen_at' => now(), 'last_seen_at' => now()]);
    $incident = app(IncidentService::class)->open($b, 'Tenant B incident (rehearsal)', null, 'rehearsal', [$f]);
    $out(['finding' => $f->id, 'finding_uuid' => $f->uuid, 'incident' => $incident->id, 'website_b' => $b->id]);
    exit(0);
}

if ($mode === 'incident') {
    $i = $site()->securityIncidents()->latest('id')->first();
    $out($i ? ['id' => $i->id, 'status' => $i->status->value, 'events' => $i->events()->pluck('type')->countBy()->all()] : ['id' => null]);
    exit(0);
}

if ($mode === 'replay') {
    // Replay: the same SECURITY_* payload (same remediation_uuid) queued again as a new job. The Connector must refuse it
    // (REMEDIATION_ALREADY_APPLIED) and the server must not change the completed remediation.
    $r = SecurityRemediation::query()->where('website_id', $site()->id)->where('status', 'completed')->latest('id')->firstOrFail();
    $job = app(JobQueue::class)->queue($site()->loadMissing('activeConnector'), $r->job->type, $r->job->payload, 'rehearsal-replay');
    $out(['replayed_job' => $job->uuid, 'type' => $job->type->value, 'remediation' => $r->uuid]);
    exit(0);
}

if ($mode === 'job') {
    $j = WebsiteJob::query()->where('uuid', $argv[3])->firstOrFail();
    $out(['type' => $j->type->value, 'status' => $j->status->value, 'result_code' => $j->result_code, 'error' => $j->error['code'] ?? null]);
    exit(0);
}

if ($mode === 'config') {
    $out(['remediation_enabled' => config('security.remediation.enabled'), 'allow_disable_plugin' => config('security.remediation.allow_disable_plugin'),
        'backup_max_age_minutes' => config('security.remediation.backup_max_age_minutes'), 'restore_enabled' => config('backup.restore.enabled'),
        'config_cached' => app()->configurationIsCached(), 'operator_downloads_enabled' => (bool) config('backup.operator_downloads.enabled')]);
    exit(0);
}

// --- Operator-assisted restore rehearsal (docs/OPERATOR_ASSISTED_RESTORE.md) ---

if ($mode === 'seed-support') {
    // Adds to the fixture a "support" operator (no backups.download, no restore, no remediation: the Owner UI grants the
    // download permission in the rehearsal) and an "owner" login. Both with TOTP; credentials are appended to
    // operators.json (0600) and never printed.
    $secrets = json_decode((string) file_get_contents($fixture.'/operators.json'), true);
    $make = function (string $name, string $email, ?array $permissions) use (&$secrets) {
        $factory = User::factory();
        $factory = $permissions === null ? $factory->owner() : $factory->operator($permissions);
        $user = $factory->create(['email' => $email, 'name' => 'Rehearsal '.$name, 'password' => bcrypt($pw = bin2hex(random_bytes(12))), 'email_verified_at' => now()]);
        $secret = Totp::generateSecret();
        $enrolled = StaffMfa::enrol($user, $secret, Totp::code($secret, Totp::step(time())), StaffMfa::passwordFingerprint($user->getAuthPassword()), StaffMfa::generation($user->id));
        if (! is_array($enrolled)) {
            fwrite(STDERR, "MFA enrolment failed for {$name}\n");
            exit(1);
        }
        $secrets[$name] = ['email' => $email, 'password' => $pw, 'totp_secret' => $secret, 'id' => $user->id];
    };
    $make('support', 'support@operators.example.invalid', [Permission::WebsitesView, Permission::BackupsView, Permission::BackupsRun, Permission::AuditView]);
    $make('owner', 'owner@owners.example.invalid', null);
    file_put_contents($fixture.'/operators.json', json_encode($secrets));
    chmod($fixture.'/operators.json', 0600);
    $out(['seeded' => ['support', 'owner']]);
    exit(0);
}

if ($mode === 'operator') {
    // Permissions an operator holds now (names only), for before/after the Owner grant.
    $u = $operator($argv[3]);
    $out(['id' => $u->id, 'permissions' => array_map(fn ($p) => $p->value, $u->operatorPermissions()), 'download' => $u->hasOperatorPermission(Permission::BackupsDownload)]);
    exit(0);
}

if ($mode === 'owner-audit') {
    // Owner audit rows (admin_audit_events) after an id, complete: event, actor, subject, data. These are what the Owner sees.
    $after = (int) ($argv[3] ?? 0);
    $rows = AdminAuditEvent::query()->where('id', '>', $after)->orderBy('id')->get();
    $out(['last_id' => (int) (AdminAuditEvent::query()->max('id') ?? 0), 'events' => $rows->map(fn ($e) => ['id' => $e->id, 'event' => $e->event,
        'actor_id' => $e->actor_user_id, 'subject_type' => $e->subject_type, 'subject_key' => $e->subject_key, 'data' => $e->data])->all()]);
    exit(0);
}

if ($mode === 'owner-audit-last-id') {
    echo (int) (AdminAuditEvent::query()->max('id') ?? 0), PHP_EOL;
    exit(0);
}

if ($mode === 'backup-uuid') {
    // uuid of the newest backup of the site with the given status and type (full by default)
    $b = $site()->backups()->where('status', $argv[3] ?? 'verified')->where('type', $argv[4] ?? 'full')->latest('id')->first();
    $iso = fn ($t) => $t?->format('Y-m-d\TH:i:s.vP');
    $out(['uuid' => $b?->uuid, 'reason' => $b?->reason->value, 'files_size' => $b?->files_size, 'database_size' => $b?->database_size, 'total_size' => $b?->total_size,
        'created_at' => $iso($b?->created_at), 'started_at' => $iso($b?->started_at), 'uploaded_at' => $iso($b?->uploaded_at), 'verified_at' => $iso($b?->verified_at),
        'wordpress_version' => $b?->wordpress_version, 'manifest' => $b?->manifest]);
    exit(0);
}

if ($mode === 'pairing-code') {
    // A new one-time pairing code for the fixture site (used after a manual restore onto a new WordPress): printed, never logged.
    $a = $site();
    echo app(PairingCodes::class)->issue($a, $a->customer->user), PHP_EOL;
    exit(0);
}

fwrite(STDERR, "Unknown mode.\n");
exit(2);
