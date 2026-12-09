#!/usr/bin/env python3
"""Root-console companion: one pinned, confined owner invitation; never logs its URL.

This adds an explicit command boundary alongside immutable helper 2.1.37.
It does not alter that helper's command catalogue or permit caller PHP/argv.
"""
import fcntl
import hashlib
import os
from pathlib import Path
import re
import stat
import sys
import types

ENTRY = Path('/usr/local/libexec/wpcaregrid-deploy/production/owner-provisioning/1.0.4/loader.py')
ENTRY_SHA256 = '2e4eb6404eba97e31816f481adda81033ad7cc83b9942663b36308af6f056b26'
OUTPUT_ROOT = Path('/root/wpcaregrid-owner-invitations')
SHA = re.compile(r'[0-9a-f]{40}\Z')
PHP = r'''
require 'vendor/autoload.php';
$app = require 'bootstrap/app.php';
$app->make(Illuminate\Contracts\Console\Kernel::class)->bootstrap();
// Invitation preparation runs while HTTP remains marketing-only. This in-process
// configuration applies solely to the fixed CLI operation, never to FPM or disk.
if (config('marketing_release.profile') !== 'marketing_only'
    || config('marketing_release.enforcement_mode') !== 'enforced') { exit(19); }
config(['marketing_release.profile' => 'production_owner', 'marketing_release.production_owner_enabled' => true]);
$profile = app(App\Release\ProductionOwnerProfile::class);
if (!$profile->identityValid()) { exit(20); }
config(['database.connections.mysql.unix_socket' => '/run/mysqld/wpcaregrid-production.sock']);
Illuminate\Support\Facades\DB::purge('mysql');
$email = $profile->ownerEmail();
$existing = App\Models\User::where('email', $email)->first();
if ($existing && (!$profile->allowsUser($existing) || $existing->hasVerifiedEmail())) { exit(21); }
$status = Illuminate\Support\Facades\Artisan::call('owner:user', ['email' => $email, '--link-only' => true, '--no-interaction' => true]);
if ($status !== 0) { exit(22); }
$output = Illuminate\Support\Facades\Artisan::output();
if (!preg_match('~https://wpcaregrid\\.com/staff/activate#token=[a-f0-9]{64}&email=[^\\s]+~', $output, $matches)) { exit(23); }
echo $matches[0], "\n";
'''


def require(condition, code):
    if not condition:
        raise ValueError(code)


def trusted_bytes(path, maximum=1000000):
    for parent in [path.parent, *path.parent.parents]:
        info = parent.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == info.st_gid == 0
                and not info.st_mode & 0o022, 'parent_untrusted')
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == info.st_gid == 0
                and info.st_nlink == 1 and not info.st_mode & 0o022
                and info.st_size <= maximum, 'file_untrusted')
        raw = os.read(fd, maximum + 1)
        after = os.fstat(fd)
        require(len(raw) <= maximum and (info.st_ino, info.st_dev, info.st_size, info.st_mtime_ns)
                == (after.st_ino, after.st_dev, after.st_size, after.st_mtime_ns), 'file_changed')
        return raw
    finally:
        os.close(fd)


def load_helper():
    raw = trusted_bytes(ENTRY)
    require(hashlib.sha256(raw).hexdigest() == ENTRY_SHA256, 'entrypoint_pin_mismatch')
    module = types.ModuleType('_owner_pinned_helper_2133')
    module.__file__ = str(ENTRY)
    exec(compile(raw, str(ENTRY), 'exec'), module.__dict__)
    return module


def fixed_command(backend, environment, profile):
    require(profile.name == 'production' and not profile.test_only, 'production_required')
    require(profile.php_fpm_uid == profile.php_fpm_gid == 33, 'identity_invalid')
    return [*backend._production_cli_prefix('www-data', 'www-data'),
            backend.SECCOMP_AA_EXEC, '-p', environment.DEPLOY_CLI_PROFILE, '--',
            environment.DEPLOY_CLI_EXECUTABLE, '-r', PHP]


def provision(application_sha):
    require(SHA.fullmatch(application_sha) is not None, 'release_sha_invalid')
    inherited = dict(os.environ)
    os.environ.clear()
    helper = load_helper()
    helper._require_root_console(inherited, uid=os.getuid(), euid=os.geteuid(),
                                 gid=os.getgid(), egid=os.getegid(), isolated=sys.flags.isolated)
    backend, profile, _, _, _ = helper.load_owner_profile()
    require(backend.preflight(profile, invoking_uid=0).get('result') == 'PASS', 'preflight_hold')
    lock = os.open(profile.state_dir / 'deploy.lock', os.O_RDWR | os.O_NOFOLLOW)
    output_fd = None
    try:
        info = os.fstat(lock)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == info.st_gid == 0
                and info.st_nlink == 1 and stat.S_IMODE(info.st_mode) == 0o600, 'lock_untrusted')
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        active, release, _ = backend._current_release(profile)
        require(active == application_sha, 'active_release_mismatch')
        manifest = backend._release_manifest(profile, release, expected_uid=0)
        require(backend._successful_receipt(profile, active, manifest.get('artifact_sha256')) is not None,
                'deployment_receipt_missing')
        backend._verify_runtime(profile, release)
        backend._verify_php_fpm_confinement(profile)
        backend._verify_seccomp_launcher()
        OUTPUT_ROOT.mkdir(mode=0o700, exist_ok=True)
        info = OUTPUT_ROOT.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == info.st_gid == 0
                and stat.S_IMODE(info.st_mode) == 0o700, 'output_directory_untrusted')
        target = OUTPUT_ROOT / (application_sha + '.invitation')
        # Reserve before DB mutation. A failed operation retains its bounded recovery file;
        # repeat invocation never rotates a token or overwrites an invitation implicitly.
        output_fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        os.fchmod(output_fd, 0o600)
        os.fsync(output_fd)
        directory_fd = os.open(OUTPUT_ROOT, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
        output = backend._run_fixed(fixed_command(backend, backend._ENVIRONMENT_MODULE, profile),
                                    cwd=release, timeout=60, maximum=4096,
                                    home=profile.shared_storage_dir)
        require(re.fullmatch(rb'https://wpcaregrid\.com/staff/activate#token=[a-f0-9]{64}&email=[^\s]+\n', output)
                is not None, 'invitation_output_invalid')
        pending = memoryview(output)
        while pending:
            written = os.write(output_fd, pending)
            require(written > 0, 'invitation_write_failed')
            pending = pending[written:]
        os.fsync(output_fd)
        backend._verify_php_fpm_confinement(profile, allow_transients=False)
        require(backend._current_release(profile)[0] == application_sha, 'release_changed')
    finally:
        if output_fd is not None:
            os.close(output_fd)
        os.close(lock)


def main(argv):
    try:
        require(len(argv) == 1, 'operation_invalid')
        provision(argv[0])
    except BaseException:
        # Exceptions and child output may contain private material; never interpolate them.
        print('OWNER_PROVISIONING=HOLD;PRIVATE_RECOVERY_REQUIRED')
        return 3
    print('OWNER_PROVISIONING=PASS;INVITATION_ROOT_ONLY')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
