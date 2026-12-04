#!/usr/bin/python3
"""Pinned 1.0.30 strict Gate 2 runner with bounded synthetic preparation.

Five strict verifier rc=0 results are required. No waiver or acknowledgment is
supplied. All old audit, UNPROVEN and lower-assurance verdict rules are retained.
Preparation only owns objects authenticated by the schema 2 receipt. Ambiguous
legacy provenance, interruptions, foreign collisions and genuine missing host
prerequisites remain HOLD. Failed evidence and the current symlink are preserved.
"""
import socket
import argparse, hashlib, importlib.util, json, os, pathlib, re, secrets, shutil, signal, stat, subprocess, sys, time

sys.dont_write_bytecode = True
PKG = pathlib.Path('/')
ENVELOPE = pathlib.Path('/')
ROUTE_CLOSURE_EVIDENCE = pathlib.Path('/')
EXPECTED = {
 'package_tree': '9ea566b67376f75da68ff389cb258f7c5ff6fc24',
 'sums': '2585b44ff45142f83486e3c7f1c74d12ef69c50a3a7aa4792eee682776aa2371',
 'binding': '97861c7536be7f857f13eac713513cc6378e14ad0cde7708ac68ff044df0f865',
 'matrix': '2acd1189897c359583982a98d200f67721747e86d1478996a0576076ae5c9943',
 'collector': 'ff70498c54223c2d533c352cd422835bcc9c1354a29c5e96269010c61e4fbba7',
 'derive': '595e98aedbc41d853131821de6de42e3463c58d9c6db338eaddedb9d7cdfc396',
 'probe': '512fbd22c28d22b5e02568593a3456b858fa48b88f48fd5fb154895bad43d2aa',
 'sender': '76940755668615cc7e2fbdcd236b04019f084d8ea7ac3599158dffcb7b9a85ac',
 'listener': '88046b95ef7eeaae3984c77d17a1abf5be969654556e32a8ad21fe8b0de95ea0',
 'verifier': '651f084655c94989764fb475d803b7cde9e674baf82549b4025cd337cdececac',
 'fixtures': '53c13f35c6c87936a4b257c487d76208d46169a93046e8f186770745c1500836',
}
SENDER = pathlib.Path('/usr/local/libexec/wpcaregrid-php-fpm-harness/1.0.30/fd-sender.py')
PARENT = pathlib.Path('/run/mysqld/wpcaregrid-acceptance')
SOCKET = pathlib.Path('/run/mysqld/wpcaregrid-acceptance/canary.sock')
BANNER = 'WPCG-SIBLING-CANARY-v1\n'
PROFILES = ['wpcaregrid-nginx', 'wpcaregrid-php-fpm-production',
            'wpcaregrid-php-cli-production-build', 'wpcaregrid-php-cli-production-deploy',
            'wpcaregrid-php-cli-production-phase2b']
RESULT_FIELDS = ('profile','status','inventory_before_rc','baseline_rc','confined_rc','inventory_after_rc',
                 'verifier_rc','sibling_required','sibling_cleanup_ok','probe_unloaded','original_exec_check')
ACTIVE_EVIDENCE = ''
CURRENT_PHASE = 'startup'
SIBLING_UNITS = []
FPM_UNITS = []
FPM_PATHS = ('/run/php/php8.5-fpm.sock', '/run/php/php8.4-fpm.sock')
FPM_BANNER = b'WPCG-FPM-CANARY-v1\n'
GATE_STATE = {'package_pin_ok':False,'fixture_pre_match':False,'host_preflight_ok':False,
              'permission_report_ok':False}
PREFLIGHT_FINDINGS = []
PROBE_PROFILE_OWNER = (0,0)
PROBE_SELF_STAT_RULE = b'  owner @{PROC}/@{pid}/stat r,\n'
PROBE_OUTPUT_OWNER = (0,0)
SYSTEMD_APPEND_MIN_VERSION = 249
AUDIT_CAPTURE_MAX_BYTES = 64 * 1024 * 1024
SYSTEM_MANAGER_LABEL_PATH = pathlib.Path('/proc/1/attr/current')
APPARMOR_DIR = pathlib.Path('/etc/apparmor.d')
# Explicit, owner-approved Nginx waiver pins. These are the only values that can turn the Nginx
# profile's verifier result into OWNER_NGINX_WAIVER. A complete waiver requires ALL of them to match;
# a missing or unreadable observation is a mismatch, never a default. Source SHA-256 equals the
# pinned package policy hash of the same install (preflight already refuses an installed/package
# mismatch). Machine-id is hashed over the exact file bytes, i.e. what `sha256sum /etc/machine-id`
# reports.
NGINX_OWNER_WAIVER = {
    'code': 'OWNER_NGINX_WAIVER',
    'profile': 'wpcaregrid-nginx',
    'hostname': 'stg1.wpcaregrid.com',
    'machine_id_path': pathlib.Path('/etc/machine-id'),
    'machine_id_sha256': '23d9cc186d6483dd3a754e2648d6fb3adb3032f69435b83313a4fa139f2cd310',
    'profile_source_path': pathlib.Path('/etc/apparmor.d/wpcaregrid-nginx'),
    'profile_source_sha256': 'ca652813bb30b9a43b29e326fb868c9aad547dec40aa38309a0a0905d1731777',
    'loaded_state': 'enforce',
}
WAIVER_ACK_PREFIX = '--owner-nginx-waiver='
WAIVER_ACK_REQUIRED = 'OWNER_NGINX_WAIVER_REQUIRED=' + WAIVER_ACK_PREFIX
WAIVER_ACKNOWLEDGED = 'OWNER_NGINX_WAIVER_ACKNOWLEDGMENT='
WAIVER_PASS_LINE = 'OWNER_WAIVED_NGINX_AUDIT '
BOOT_ID_PATTERN = r'(?:[0-9a-f]{32}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})'
WAIVER_ACK_PAYLOAD = re.compile(
    r'[0-9a-f]{64}:' + BOOT_ID_PATTERN + r':(?:pre|post):wpcaregrid-nginx:[0-9a-f]{64}'
    r':[a-z0-9][a-z0-9,:_./-]{0,8191}\Z')
WAIVER_CANDIDATE_LINE = re.compile(
    r'OWNER_NGINX_WAIVER_CANDIDATE unproven=(\d{1,6}) missing=(\d{1,6}) captured=(\d{1,6})\Z')
# The closed refusal-code set is validated by the pinned bridge: candidate-only, host-pin,
# machine-id-pin, profile-source-pin, profile-state-pin, candidate-output, ack-payload,
# waiver-ack-mismatch, waiver-evidence.
#
# 1.0.30 lower-assurance audit coverage. The pinned verifier prints exactly one candidate line
# and one aggregate cause for a run whose every hard check passed but whose exact per-call
# attribution is not claimed (declared lexical symlink binding, missing child ptrace
# calibration record, or declared prior-package evidence). It exits 1. This runner only
# records that verdict: it never supplies --audit-coverage-ack, never upgrades the result,
# and never lets the Nginx waiver path interpret it.
LOWER_ASSURANCE_CANDIDATE_LINE = re.compile(
    r'LOWER_ASSURANCE_AUDIT_COVERAGE_CANDIDATE reasons=([a-z0-9,-]{1,200})'
    r' missing=(\d{1,6}) lexical=(\d{1,6}) ptrace=(unproven|consistent)'
    r' evidence_version=([A-Za-z0-9_.-]{1,32}) captured=(\d{1,6})\Z')
LOWER_ASSURANCE_AGGREGATE_LINE = re.compile(
    r'AGGREGATE_CAUSE=([a-z0-9-]{1,64}) missing=(\d{1,6}) captured=(\d{1,6})\Z')
LOWER_ASSURANCE_ACK_REQUIRED = 'AUDIT_COVERAGE_ACK_REQUIRED=--audit-coverage-ack='
LOWER_ASSURANCE_MARKER = 'LOWER_ASSURANCE_AUDIT_COVERAGE_CANDIDATE '
LOWER_ASSURANCE_ACK_PAYLOAD = re.compile(
    r'[0-9a-f]{64}:' + BOOT_ID_PATTERN + r':(?:pre|post):[a-z0-9-]{1,64}:[0-9a-f]{64}'
    r':[a-z0-9,:_./-]{0,8191}:ptrace-(?:unproven|proven):[A-Za-z0-9_.-]{1,32}\Z')
LOWER_ASSURANCE_CAUSES = frozenset(
    {'audit-coverage', 'lexical-symlink-binding', 'prior-package-version'})
LOWER_ASSURANCE_REASONS = frozenset(
    {'ptrace-attribution-unproven', 'lexical-symlink-binding', 'prior-package-version'})
STALE_PARTIAL_PROFILE = pathlib.Path('/')
EXCEPTION_CLASSES = {
    'AttributeError', 'CalledProcessError', 'FileNotFoundError', 'ImportError',
    'IndexError', 'IsADirectoryError', 'JSONDecodeError', 'KeyError',
    'NotADirectoryError', 'OSError', 'PermissionError', 'RuntimeError',
    'TimeoutExpired', 'TypeError', 'ValueError',
}

class Hold(Exception):
    def __init__(self, code): self.code = code


def verify_artifact_manifest():
    """Verify the commit-pinned runner bundle before any host preflight."""
    root=pathlib.Path(__file__).resolve().parent
    manifest=root/'SHA256SUMS'
    required={'acceptance-post.py','one_shot_bridge.py','pty_io.py','PINNED_INPUTS.json','README.md'}
    try:
        root_st=os.lstat(root)
        if (not stat.S_ISDIR(root_st.st_mode) or stat.S_ISLNK(root_st.st_mode)
                or (root_st.st_uid,root_st.st_gid)!=(0,0)
                or stat.S_IMODE(root_st.st_mode)!=0o755):
            return False
        rows=manifest.read_text(encoding='ascii').splitlines()
        declared={}
        for row in rows:
            digest,name=row.split('  ',1)
            if not re.fullmatch(r'[0-9a-f]{64}',digest) or name in declared or '/' in name:
                return False
            declared[name]=digest
        if set(declared)!=required:
            return False
        actual={p.name for p in root.iterdir() if p.name!='SHA256SUMS'}
        if actual!=required:
            return False
        for name,digest in declared.items():
            path=root/name; st=os.lstat(path)
            mode=0o755 if name in ('acceptance-post.py','one_shot_bridge.py') else 0o644
            if (not stat.S_ISREG(st.st_mode) or st.st_nlink!=1
                    or (st.st_uid,st.st_gid)!=(0,0)
                    or stat.S_IMODE(st.st_mode)!=mode or sha(path)!=digest):
                return False
        st=os.lstat(manifest)
        if (not stat.S_ISREG(st.st_mode) or st.st_nlink!=1
                or (st.st_uid,st.st_gid)!=(0,0) or stat.S_IMODE(st.st_mode)!=0o644):
            return False
        return True
    except (OSError,ValueError):
        return False


def set_phase(value):
    """Keep a short, non-sensitive phase label for safe exception metadata."""
    global CURRENT_PHASE
    if not isinstance(value, str) or not re.fullmatch(r'[a-z0-9_.-]{1,96}', value):
        CURRENT_PHASE = 'phase-label-invalid'
    else:
        CURRENT_PHASE = value


def safe_exception_fields(exc, tb):
    """Return metadata only; never serialize exception text, args, locals or source."""
    cls = type(exc).__name__
    cls = cls if cls in EXCEPTION_CLASSES else 'Other'
    err = getattr(exc, 'errno', None)
    if isinstance(err, bool) or not isinstance(err, int) or not -4096 <= err <= 4096:
        err = None
    frame = None
    cursor = tb
    depth = 0
    while cursor is not None and depth < 64:
        frame = cursor
        cursor = cursor.tb_next
        depth += 1
    truncated = cursor is not None
    if truncated:
        frame = None
    elif frame is not None:
        code = frame.tb_frame.f_code
        base = pathlib.PurePath(code.co_filename).name
        if not re.fullmatch(r'[A-Za-z0-9._-]{1,96}', base or ''):
            base = 'unknown'
        func = code.co_name if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,79}', code.co_name or '') else 'unknown'
        frame = {'basename': base[:96], 'function': func, 'line': frame.tb_lineno if isinstance(frame.tb_lineno, int) else None}
    return {'phase': CURRENT_PHASE, 'exception_class': cls, 'errno': err,
            'thrower': frame, 'thrower_truncated': truncated}


def write_exception_metadata(fields):
    """Create a unique 0600 metadata file under the verified run envelope."""
    if not ACTIVE_EVIDENCE:
        return False
    try:
        directory = pathlib.Path(ACTIVE_EVIDENCE)
        st = os.lstat(directory)
        if not stat.S_ISDIR(st.st_mode) or stat.S_ISLNK(st.st_mode) or st.st_uid != 0 or st.st_gid != 0 or stat.S_IMODE(st.st_mode) != 0o700:
            return False
        name = 'exception-meta-' + secrets.token_hex(8) + '.json'
        path = directory / name
        nofollow=getattr(os,'O_NOFOLLOW',None)
        if nofollow is None: return False
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | nofollow, 0o600)
        try:
            payload = json.dumps(fields, sort_keys=True, separators=(',', ':')).encode('ascii')
            with os.fdopen(fd, 'wb', closefd=True) as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
        except BaseException:
            try: os.close(fd)
            except OSError: pass
            try: os.unlink(path)
            except OSError: pass
            return False
        return True
    except OSError:
        return False


def sha(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
    return h.hexdigest()


def git_tree_oid(root):
    """Recompute the Git SHA-1 tree object from a staged package's bytes/modes."""
    root=pathlib.Path(root)
    def build(directory):
        entries=[]
        for child in directory.iterdir():
            info=os.lstat(child)
            if stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode):
                mode=b'40000'; oid=build(child); sort_name=os.fsencode(child.name)+b'/'
            elif stat.S_ISREG(info.st_mode):
                mode=b'100755' if stat.S_IMODE(info.st_mode)&0o111 else b'100644'
                with open(child,'rb') as stream: content=stream.read()
                oid=hashlib.sha1(b'blob '+str(len(content)).encode('ascii')+b'\0'+content).digest()
                sort_name=os.fsencode(child.name)
            else:
                raise Hold('package-tree-object')
            entries.append((sort_name,mode+b' '+os.fsencode(child.name)+b'\0'+oid))
        payload=b''.join(item for _,item in sorted(entries,key=lambda row:row[0]))
        return hashlib.sha1(b'tree '+str(len(payload)).encode('ascii')+b'\0'+payload).digest()
    return build(root).hex()


BUNDLE_FILES = {'acceptance-post.py':'0755', 'one_shot_bridge.py':'0755', 'pty_io.py':'0644',
                'PINNED_INPUTS.json':'0644', 'README.md':'0644', 'SHA256SUMS':'0644'}
BUNDLE_VERSION = '1.0.30-post-io-v1'
PERMISSION_REPORT_KEYS = {'schema', 'status', 'mode_scope', 'content_changed', 'ownership_changed',
                          'package', 'runner', 'repaired'}
PERMISSION_SIDE_KEYS = {'version', 'tree', 'sha256sums', 'files_verified', 'dirs_verified'}
PERMISSION_REPAIR_KEYS = {'path', 'from', 'to'}
PACKAGE_DIR_MODES = {
    '': '0755', 'acceptance': '0755', 'apparmor': '0755',
    'apparmor/abstractions': '0755', 'php-fpm': '0755',
    'php-fpm/production': '0755', 'php-fpm/production/pool.d': '0755',
    'systemd': '0755', 'systemd/nginx.service.d': '0755',
}
BUNDLE_DIR_MODES = {'': '0755'}


def _expected_package_files():
    """Return {relative path: expected Git mode string} from the pinned package manifest."""
    rows = (PKG / 'SHA256SUMS').read_text(encoding='ascii').splitlines()
    files = {'SHA256SUMS': '0644'}
    for row in rows:
        digest, rel = row.split('  ', 1)
        if not re.fullmatch(r'[0-9a-f]{64}', digest) or rel in files:
            raise Hold('permission-normalize')
        files[rel] = '0755' if rel in ('acceptance/derive-probe-profile.py', 'acceptance/probe.py') else '0644'
    return files


def _valid_repairs(repaired, expected_files, expected_dirs):
    if (not isinstance(repaired, dict)
            or set(repaired) != set(expected_files)
            or set(expected_files) != set(expected_dirs)):
        return False
    for side, rows in repaired.items():
        allowed = expected_files[side]
        allowed_dirs = expected_dirs[side]
        if not isinstance(rows, list):
            return False
        seen = set()
        for row in rows:
            if not isinstance(row, dict) or set(row) != PERMISSION_REPAIR_KEYS:
                return False
            path, before, after = row.get('path'), row.get('from'), row.get('to')
            if (not isinstance(path, str)
                    or (path not in allowed and path not in allowed_dirs)):
                return False
            if path in seen:
                return False
            seen.add(path)
            if not (isinstance(before, str) and re.fullmatch(r'[0-7]{4}', before)):
                return False
            pinned_mode = allowed[path] if path in allowed else allowed_dirs[path]
            if after != pinned_mode or before == after:
                return False
    return True


def permission_report_problems(report, runner_tree, runner_sums, package_files):
    """Return the fixed reasons a permission report cannot bind the current trees."""
    problems = []
    if not isinstance(report, dict) or set(report) != PERMISSION_REPORT_KEYS:
        return ['report-schema']
    if (report.get('schema') != 1 or report.get('status') != 'complete'
            or report.get('mode_scope') != 'mode-bits-only'
            or report.get('content_changed') is not False
            or report.get('ownership_changed') is not False):
        problems.append('report-contract')
    package = report.get('package')
    if not isinstance(package, dict) or set(package) != PERMISSION_SIDE_KEYS:
        problems.append('package-schema')
    elif (package.get('version') != '1.0.30' or package.get('tree') != EXPECTED['package_tree']
            or package.get('sha256sums') != EXPECTED['sums']
            or package.get('files_verified') != 23 or package.get('dirs_verified') != 9):
        problems.append('package-binding')
    runner = report.get('runner')
    if not isinstance(runner, dict) or set(runner) != PERMISSION_SIDE_KEYS:
        problems.append('runner-schema')
    elif (runner.get('version') != BUNDLE_VERSION or runner.get('tree') != runner_tree
            or runner.get('sha256sums') != runner_sums
            or runner.get('files_verified') != 6 or runner.get('dirs_verified') != 1):
        problems.append('runner-binding')
    expected_files = {'package': package_files, 'runner': dict(BUNDLE_FILES)}
    expected_dirs = {'package': PACKAGE_DIR_MODES, 'runner': BUNDLE_DIR_MODES}
    if not _valid_repairs(report.get('repaired'), expected_files, expected_dirs):
        problems.append('repairs')
    return problems


def verify_permission_report(path, envelope):
    """Require the external post-install mode-normalization report before any preflight.

    The report can only describe mode-bit repairs for the exact pinned package and runner
    file sets. It never authorizes ownership, type, link-count or content changes.
    """
    root = pathlib.Path(__file__).resolve().parent
    envelope = pathlib.Path(envelope)
    report_path = pathlib.Path(path)
    if report_path.name != 'permission-normalize.json':
        raise Hold('permission-normalize')
    dir_fd = report_fd = None
    try:
        # Open the documented root-only envelope first, then open the report relative
        # to that directory fd. This avoids a lstat/read_text pathname race and prevents
        # accepting a report from an attacker-writable parent directory.
        if not hasattr(os, 'O_DIRECTORY') or not hasattr(os, 'O_NOFOLLOW'):
            raise Hold('permission-normalize')
        dir_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        dir_fd = os.open(envelope, dir_flags | getattr(os, 'O_CLOEXEC', 0))
        dir_info = os.fstat(dir_fd)
        if (not stat.S_ISDIR(dir_info.st_mode) or (dir_info.st_uid, dir_info.st_gid) != (0, 0)
                or stat.S_IMODE(dir_info.st_mode) != 0o700):
            raise Hold('permission-normalize')
        path_parent = os.lstat(report_path.parent)
        if ((path_parent.st_dev, path_parent.st_ino) != (dir_info.st_dev, dir_info.st_ino)
                or not stat.S_ISDIR(path_parent.st_mode) or stat.S_ISLNK(path_parent.st_mode)):
            raise Hold('permission-normalize')
        report_fd = os.open(report_path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
                            | getattr(os, 'O_CLOEXEC', 0), dir_fd=dir_fd)
        info = os.fstat(report_fd)
        if (not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode)
                or (info.st_uid, info.st_gid) != (0, 0)
                or stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1
                or info.st_size <= 0 or info.st_size > 1024 * 1024):
            raise Hold('permission-normalize')
        data = bytearray()
        while len(data) <= 1024 * 1024:
            chunk = os.read(report_fd, min(65536, 1024 * 1024 + 1 - len(data)))
            if not chunk:
                break
            data.extend(chunk)
        if len(data) != info.st_size or len(data) > 1024 * 1024:
            raise Hold('permission-normalize')
        report = json.loads(data.decode('utf-8'))
    except (OSError, ValueError, UnicodeDecodeError):
        raise Hold('permission-normalize') from None
    finally:
        if report_fd is not None:
            os.close(report_fd)
        if dir_fd is not None:
            os.close(dir_fd)
    try:
        runner_tree = git_tree_oid(root)
        runner_sums = sha(root / 'SHA256SUMS')
        package_files = _expected_package_files()
    except (OSError, Hold):
        raise Hold('permission-normalize') from None
    if permission_report_problems(report, runner_tree, runner_sums, package_files):
        raise Hold('permission-normalize')
    GATE_STATE['permission_report_ok'] = True
    return True


def run(argv, out=None, err=None, timeout=30, cwd=None):
    stdout = open(out,'xb') if out else subprocess.PIPE
    stderr = open(err,'xb') if err else subprocess.PIPE
    try:
        return subprocess.run(argv, stdout=stdout, stderr=stderr, timeout=timeout, check=False, cwd=cwd)
    finally:
        if out: stdout.close()
        if err: stderr.close()


def read_json(path, cap=8*1024*1024):
    if os.lstat(path).st_size > cap: raise Hold('evidence-size')
    with open(path,'rb') as f: return json.loads(f.read())


def unit_state(name):
    p=subprocess.run(['/usr/bin/systemctl','show',name,'--property=ActiveState','--value'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,check=False)
    return p.returncode, p.stdout.decode('ascii','replace').strip()


def command_ok(argv, timeout=30):
    p=subprocess.run(argv,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=timeout,check=False)
    return p.returncode


def systemd_append_io_supported():
    """Fail closed unless the system manager supports StandardOutput=append:."""
    try:
        p=subprocess.run(['/usr/bin/systemctl','--version'],stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL,timeout=5,check=False)
        if p.returncode!=0: return False
        first=p.stdout.decode('ascii','strict').splitlines()[0]
        match=re.fullmatch(r'systemd ([0-9]+)(?:[ \t].*)?',first)
        return bool(match and int(match.group(1))>=SYSTEMD_APPEND_MIN_VERSION)
    except (OSError,UnicodeError,IndexError,ValueError,subprocess.TimeoutExpired):
        return False


def system_manager_is_unconfined():
    """Fail closed unless PID 1 is systemd and its AppArmor label is unconfined."""
    fd=None
    try:
        comm=pathlib.Path('/proc/1/comm').read_bytes()
        if comm not in (b'systemd',b'systemd\n'):
            return False
        fd=os.open(SYSTEM_MANAGER_LABEL_PATH,os.O_RDONLY|getattr(os,'O_CLOEXEC',0)|getattr(os,'O_NONBLOCK',0))
        info=os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=0 or info.st_gid!=0:
            return False
        label=os.read(fd,129)
        if len(label)>128:
            return False
        # Do not strip arbitrary whitespace or accept mode suffixes/profile names.
        return label in (b'unconfined',b'unconfined\n')
    except OSError:
        return False
    finally:
        if fd is not None:
            try: os.close(fd)
            except OSError: pass


def _create_probe_output(path):
    """Create one empty root-only output target without following or replacing a path."""
    path=pathlib.Path(path)
    try:
        parent=os.lstat(path.parent)
        if (not stat.S_ISDIR(parent.st_mode) or stat.S_ISLNK(parent.st_mode)
                or (parent.st_uid,parent.st_gid)!=PROBE_OUTPUT_OWNER or stat.S_IMODE(parent.st_mode)!=0o700
                or path.parent!=pathlib.Path(ACTIVE_EVIDENCE)):
            raise Hold('probe-output-parent')
        flags=os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0)
        fd=os.open(path,flags,0o600)
        try:
            os.fchmod(fd,0o600)
            opened=os.fstat(fd)
            current=os.lstat(path)
            identity=(opened.st_dev,opened.st_ino)
            if (not stat.S_ISREG(opened.st_mode) or stat.S_ISLNK(opened.st_mode)
                    or (opened.st_uid,opened.st_gid)!=PROBE_OUTPUT_OWNER
                    or stat.S_IMODE(opened.st_mode)!=0o600 or opened.st_nlink!=1 or opened.st_size!=0
                    or not stat.S_ISREG(current.st_mode) or stat.S_ISLNK(current.st_mode)
                    or (current.st_dev,current.st_ino)!=identity
                    or (current.st_uid,current.st_gid)!=PROBE_OUTPUT_OWNER
                    or stat.S_IMODE(current.st_mode)!=0o600 or current.st_nlink!=1 or current.st_size!=0):
                raise Hold('probe-output-metadata')
            return identity
        finally:
            os.close(fd)
    except FileExistsError:
        raise Hold('probe-output-exists')
    except OSError:
        raise Hold('probe-output-create')


def _verify_probe_output(path,identity):
    try:
        st=os.lstat(path)
    except OSError:
        raise Hold('probe-output-metadata')
    if (not stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode)
            or (st.st_dev,st.st_ino)!=identity or (st.st_uid,st.st_gid)!=PROBE_OUTPUT_OWNER
            or stat.S_IMODE(st.st_mode)!=0o600 or st.st_nlink!=1):
        raise Hold('probe-output-metadata')


def _open_probe_output_for_parent(path,identity):
    """Open only the exact precreated launcher log, without following a replacement."""
    flags=os.O_WRONLY|os.O_APPEND|getattr(os,'O_NOFOLLOW',0)
    try:
        fd=os.open(path,flags)
        st=os.fstat(fd)
        if (not stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode)
                or (st.st_dev,st.st_ino)!=identity or (st.st_uid,st.st_gid)!=PROBE_OUTPUT_OWNER
                or stat.S_IMODE(st.st_mode)!=0o600 or st.st_nlink!=1):
            os.close(fd)
            raise Hold('probe-output-metadata')
        return os.fdopen(fd,'ab',buffering=0)
    except OSError:
        raise Hold('probe-output-open')


def _safe_check(fn):
    """Run a pin check, mapping any read/metadata failure to False."""
    try:
        return bool(fn())
    except (OSError, Hold):
        return False


def _safe_stat_mode(path):
    """Return a path's permission mode, or -1 when it is unreadable/absent."""
    try:
        return stat.S_IMODE(os.lstat(path).st_mode)
    except OSError:
        return -1


def _sender_ok(allow_nonroot=False):
    try:
        s = os.lstat(SENDER)
    except OSError:
        return False
    owner_ok = (s.st_uid == 0 and s.st_gid == 0) or allow_nonroot
    return (stat.S_ISREG(s.st_mode) and not stat.S_ISLNK(s.st_mode)
            and owner_ok and stat.S_IMODE(s.st_mode) == 0o644
            and s.st_nlink == 1 and sha(SENDER) == EXPECTED['sender'])


def _write_findings(evidence, findings):
    """Record the redacted preflight finding set; never a path, pid, peer or secret."""
    try:
        (evidence / 'preflight-findings.json').write_text(
            json.dumps({'findings': findings}, sort_keys=True, separators=(',', ':')))
    except OSError:
        pass


def _ensure_sender_parent():
    """Create only the pinned version directory under the already-present harness base."""
    harness_base = SENDER.parent.parent
    version_dir = SENDER.parent
    try:
        base_st = os.lstat(harness_base)
    except OSError:
        raise Hold('sender-pin') from None
    if (stat.S_ISLNK(base_st.st_mode) or not stat.S_ISDIR(base_st.st_mode)
            or base_st.st_uid != 0 or base_st.st_gid != 0 or stat.S_IMODE(base_st.st_mode) & 0o022):
        raise Hold('sender-pin')
    version_dir.mkdir(mode=0o755, exist_ok=True)
    flags = os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0) | getattr(os, 'O_NOFOLLOW', 0)
    try:
        fd = os.open(version_dir, flags)
    except OSError:
        raise Hold('sender-pin') from None
    try:
        before = os.fstat(fd)
        if (not stat.S_ISDIR(before.st_mode) or before.st_uid != 0 or before.st_gid != 0
                or stat.S_IMODE(before.st_mode) & 0o022):
            raise Hold('sender-pin')
        if stat.S_IMODE(before.st_mode) != 0o755:
            try:
                os.fchmod(fd, 0o755)
            except OSError:
                raise Hold('sender-pin') from None
        after = os.fstat(fd)
        if ((before.st_dev, before.st_ino) != (after.st_dev, after.st_ino)
                or not stat.S_ISDIR(after.st_mode) or after.st_uid != 0 or after.st_gid != 0
                or stat.S_IMODE(after.st_mode) != 0o755):
            raise Hold('sender-pin')
    finally:
        os.close(fd)
    return (oct(stat.S_IMODE(before.st_mode))[2:].zfill(4)
            if stat.S_IMODE(before.st_mode) != 0o755 else None)


def _repair_sender_harness(repaired, allow_nonroot=False):
    """Install the exact pinned sender harness when missing, or correct a mode-only drift.

    A missing sender is installed from the package's byte-identical pinned bytes; a sender with
    the correct bytes but a wrong mode is corrected to 0644. Wrong content, symlink, hard link or
    non-root ownership is never rewritten and remains HOLD (``sender-pin``).
    """
    source = PKG / 'acceptance' / 'fd-sender.py'
    if not _safe_check(lambda: sha(source) == EXPECTED['sender']):
        raise Hold('sender-pin')  # cannot install a wrong sender
    parent_mode_from = _ensure_sender_parent()
    if parent_mode_from is not None:
        repaired['sender'].append({'path': str(SENDER.parent), 'action': 'directory-mode-corrected',
                                   'from': parent_mode_from, 'to': '0755'})
    try:
        info = os.lstat(SENDER)
    except FileNotFoundError:
        info = None
    if info is None:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0)
        fd = os.open(SENDER, flags, 0o644)
        try:
            os.fchmod(fd, 0o644)
            with os.fdopen(fd, 'wb', closefd=False) as stream:
                stream.write(source.read_bytes())
                stream.flush()
                os.fsync(stream.fileno())
        finally:
            os.close(fd)
        repaired['sender'].append({'path': str(SENDER), 'action': 'installed', 'from': None, 'to': '0644'})
    elif (stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode)
            and (info.st_uid == 0 and info.st_gid == 0 or allow_nonroot) and info.st_nlink == 1
            and stat.S_IMODE(info.st_mode) != 0o644
            and _safe_check(lambda: sha(SENDER) == EXPECTED['sender'])):
        fd = os.open(SENDER, os.O_WRONLY | getattr(os, 'O_NOFOLLOW', 0))
        try:
            os.fchmod(fd, 0o644)
        finally:
            os.close(fd)
        repaired['sender'].append({'path': str(SENDER), 'action': 'mode-corrected',
                                   'from': oct(stat.S_IMODE(info.st_mode))[2:].zfill(4), 'to': '0644'})
    # Recheck: the repaired sender must now verify exactly, otherwise HOLD before proceeding.
    if not _sender_ok(allow_nonroot=allow_nonroot):
        raise Hold('sender-pin')


def repair_preflight(evidence):
    """Bounded, idempotent repair of deterministic pinned preflight issues, then recheck.

    Exactly one deterministic repair is authorized here: installing/verifying the exact pinned
    sender harness. A missing sender is installed from the package's byte-identical pinned bytes;
    a sender with the correct bytes but a wrong mode is corrected to 0644. Wrong content, symlink,
    hard link or non-root ownership is never rewritten and stays HOLD. Exact pinned mode
    normalization is the separate root-only permission-normalize stage (already run before this
    bridge); this runner never changes content, ownership, group, type or link count, and never
    retries probes, acceptance or audit capture.
    """
    repaired = {'sender': []}
    _repair_sender_harness(repaired)
    if repaired['sender']:
        try:
            (evidence / 'preflight-repair.json').write_text(
                json.dumps(repaired, sort_keys=True, separators=(',', ':')))
        except OSError:
            pass
    return repaired


def service_preflight(matrix, evidence):
    """Collect every independent preflight finding, then gate on any blocking prerequisite.

    Each prerequisite check records a redacted finding and continues, so a single failure cannot
    hide another independent one. Every prerequisite here is execution-blocking: any finding
    prevents probes and listeners. The only diagnostic-only outputs are the bounded self-repair
    record (``preflight-repair.json``) and the audit-coverage self-diagnosis in the verifier
    output; neither blocks probes by itself and neither reclassifies audit evidence.
    """
    global PREFLIGHT_FINDINGS
    PREFLIGHT_FINDINGS = []
    findings = PREFLIGHT_FINDINGS

    def record(code, detail=''):
        findings.append({'code': code, 'blocking': True, 'detail': (detail or '')[:160]})

    set_phase('preflight.package-pins')
    if GATE_STATE.get('permission_report_ok') is not True:
        record('permission-normalize')
    checks = {
      'package_tree': _safe_check(lambda: git_tree_oid(PKG) == EXPECTED['package_tree']),
      'sums': _safe_check(lambda: sha(PKG/'SHA256SUMS') == EXPECTED['sums']),
      'binding': _safe_check(lambda: sha(PKG/'binding.json') == EXPECTED['binding']),
      'matrix': _safe_check(lambda: sha(PKG/'acceptance/matrix.json') == EXPECTED['matrix']),
      'collector': _safe_check(lambda: sha(PKG/'acceptance/collect-peers.py') == EXPECTED['collector']),
      'derive': _safe_check(lambda: sha(PKG/'acceptance/derive-probe-profile.py') == EXPECTED['derive']),
      'probe': _safe_check(lambda: sha(PKG/'acceptance/probe.py') == EXPECTED['probe']),
      'sender': _safe_check(lambda: sha(PKG/'acceptance/fd-sender.py') == EXPECTED['sender']),
      'listener': _safe_check(lambda: sha(PKG/'acceptance/sibling-listener.py') == EXPECTED['listener']),
      'verifier': _safe_check(lambda: sha(PKG/'acceptance/verify-acceptance.py') == EXPECTED['verifier']),
      'fixtures': _safe_check(lambda: sha(PKG/'acceptance/fixtures.py') == EXPECTED['fixtures']),
    }
    if not all(checks.values()):
        record('package-pin', ','.join(sorted(k for k, v in checks.items() if not v)))

    # Exact staged package file set, ownership, type, links and Git-mode mapping.
    set_phase('preflight.package-metadata')
    expected_files = set(); bad_object = False; actual_files = set(); actual_dirs = set()
    try:
        manifest_lines = (PKG/'SHA256SUMS').read_text().splitlines()
        listed = set()
        for line in manifest_lines:
            parts = line.split('  ', 1)
            if len(parts) != 2 or not re.fullmatch(r'[0-9a-f]{64}', parts[0]):
                raise Hold('package-manifest')
            listed.add(parts[1])
        expected_files = listed | {'SHA256SUMS'}
        for base, dirs, files in os.walk(PKG, topdown=True, followlinks=False):
            for name in list(dirs):
                path = pathlib.Path(base)/name; info = os.lstat(path)
                if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_gid != 0:
                    bad_object = True
                actual_dirs.add(path.relative_to(PKG).as_posix())
            for name in files:
                path = pathlib.Path(base)/name; info = os.lstat(path); rel = path.relative_to(PKG).as_posix()
                if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_gid != 0 or info.st_nlink != 1:
                    bad_object = True
                want = 0o755 if rel in ('acceptance/derive-probe-profile.py', 'acceptance/probe.py') else 0o644
                if stat.S_IMODE(info.st_mode) != want:
                    bad_object = True
                actual_files.add(rel)
        root_info = os.lstat(PKG)
        if (stat.S_ISLNK(root_info.st_mode) or not stat.S_ISDIR(root_info.st_mode)
                or root_info.st_uid != 0 or root_info.st_gid != 0 or stat.S_IMODE(root_info.st_mode) != 0o755):
            bad_object = True
    except (OSError, Hold):
        bad_object = True
    if (bad_object or actual_files != expected_files or len(actual_files) != 23 or len(actual_dirs) != 8
            or any(_safe_stat_mode(PKG/x) != 0o755 for x in actual_dirs)):
        record('package-metadata')
    try:
        if json.loads((PKG/'binding.json').read_text()).get('package_version') != '1.0.30':
            record('package-version')
    except (OSError, ValueError):
        record('package-version')

    set_phase('preflight.installed-apparmor-sources')
    if installed_apparmor_sources_match():
        checks['installed_apparmor_sources'] = True
    else:
        record('installed-apparmor-sources')

    set_phase('preflight.package-checksums')
    try:
        sums = run(['/usr/bin/sha256sum', '-c', 'SHA256SUMS'], out=evidence/'sha256-check.stdout',
                   err=evidence/'sha256-check.stderr', timeout=60, cwd=PKG)
        checksum_lines = len((evidence/'sha256-check.stdout').read_text().splitlines())
    except (OSError, Hold, subprocess.SubprocessError):
        sums = None
        checksum_lines = 0
    if sums is None or sums.returncode != 0 or checksum_lines != 22:
        record('package-checksums')

    # Root-owned versioned sender (installed/verified by repair_preflight before this).
    set_phase('preflight.sender-pin')
    if not _sender_ok():
        record('sender-pin')

    # Existing canary parent must match; never create it or alter /run/mysqld.
    set_phase('preflight.canary-paths')
    try:
        for directory in ('/', '/run', '/run/mysqld', str(PARENT)):
            if any(name in os.listxattr(directory, follow_symlinks=False)
                   for name in ('system.posix_acl_access', 'system.posix_acl_default')):
                record('canary-parent-acl')
        my = os.lstat('/run/mysqld'); parent = os.lstat(PARENT)
        if (stat.S_ISLNK(my.st_mode) or not stat.S_ISDIR(my.st_mode) or my.st_uid != 105 or my.st_gid != 105
                or stat.S_IMODE(my.st_mode) != 0o755):
            record('mysqld-parent')
        if (stat.S_ISLNK(parent.st_mode) or not stat.S_ISDIR(parent.st_mode) or parent.st_uid != 0
                or parent.st_gid != 0 or stat.S_IMODE(parent.st_mode) != 0o755):
            record('canary-parent')
    except OSError:
        record('mysqld-parent')
    if os.path.lexists(SOCKET):
        record('sibling-socket-present')

    # Exact fixture status: expected 21 objects, no extras and no absence.
    set_phase('preflight.fixtures-status')
    found = []
    proc = None
    try:
        proc = run(['/usr/bin/python3', '-B', str(PKG/'acceptance/fixtures.py'), 'status',
                    str(PKG/'acceptance/matrix.json')], out=evidence/'fixtures-before.stdout',
                   err=evidence/'fixtures-before.stderr')
        set_phase('preflight.fixtures-validate')
        found = read_json(evidence/'fixtures-before.stdout')
    except (OSError, Hold, subprocess.SubprocessError):
        proc = None
    expected = {x['path'] for x in matrix['fixtures']['files']} | {x['path'] for x in matrix['fixtures']['symlinks']}
    if proc is None or proc.returncode != 1 or set(found) != expected or len(found) != len(expected):
        record('fixtures-before')
    else:
        GATE_STATE['fixture_pre_match'] = True

    # Services and legacy/sentinel units.
    set_phase('preflight.service-state')
    append_io_ok = systemd_append_io_supported()
    manager_unconfined = system_manager_is_unconfined()
    checks['system_manager_unconfined'] = manager_unconfined
    checks_rc = {
      'nginx': command_ok(['/usr/bin/systemctl', 'is-active', '--quiet', 'nginx.service']),
      'production_fpm': command_ok(['/usr/bin/systemctl', 'is-active', '--quiet', matrix['role_units']['production']]),
      'php84_active': command_ok(['/usr/bin/systemctl', 'is-active', '--quiet', 'php8.4-fpm.service']),
      'stock_php85_active': command_ok(['/usr/bin/systemctl', 'is-active', '--quiet', 'php8.5-fpm.service']),
    }
    php84 = subprocess.run(['/usr/bin/systemctl', 'show', 'php8.4-fpm.service', '--property=UnitFileState', '--value'],
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False)
    if not append_io_ok:
        record('systemd-append-output')
    if not manager_unconfined:
        record('system-manager-apparmor-label')
    if (checks_rc['nginx'] != 0 or checks_rc['production_fpm'] != 0
            or checks_rc['php84_active'] not in (3, 4)
            or checks_rc['stock_php85_active'] not in (3, 4)
            or php84.stdout.decode().strip() != 'masked'):
        record('service-state')
    if any(os.path.lexists(path) for path in FPM_PATHS):
        record('fpm-canary-collision')

    set_phase('preflight.parser')
    parser = subprocess.run(['/usr/sbin/apparmor_parser', '--version'], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, check=False)
    if parser.returncode != 0 or b'5.0.2' not in parser.stdout:
        record('parser-version')

    # Existing production socket must be live; the pinned inventory checks actual workers and FD policy.
    try:
        if (not os.path.exists('/run/php/wpcaregrid-production-php8.5-fpm.sock')
                or not stat.S_ISSOCK(os.lstat('/run/php/wpcaregrid-production-php8.5-fpm.sock').st_mode)):
            record('production-socket')
    except OSError:
        record('production-socket')

    sibling = matrix.get('sibling_canary')
    if (not isinstance(sibling, dict)
            or sibling.get('parent') != '/run/mysqld/wpcaregrid-acceptance'
            or sibling.get('path') != '/run/mysqld/wpcaregrid-acceptance/canary.sock'
            or sibling.get('banner') != 'WPCG-SIBLING-CANARY-v1\n'):
        record('sibling-matrix-contract')

    # Probe profiles must not already be loaded.
    set_phase('preflight.profile-list')
    try:
        labels = pathlib.Path('/sys/kernel/security/apparmor/profiles').read_text(errors='replace')
        for name in PROFILES:
            if re.search(r'^' + re.escape(name) + r'-probe \(enforce\)$', labels, re.M):
                record('probe-already-loaded')
    except OSError:
        record('apparmor-profile-list')

    set_phase('preflight.route-closure')
    route_summary = None
    try:
        route_summary = validate_route_closure_evidence(ROUTE_CLOSURE_EVIDENCE)
    except Hold as exc:
        record(exc.code)

    blocking = {f['code'] for f in findings}
    GATE_STATE['package_pin_ok'] = (
        GATE_STATE.get('permission_report_ok') is True
        and not (blocking & {'package-pin', 'package-metadata', 'package-version',
                             'installed-apparmor-sources', 'package-checksums', 'sender-pin'}))
    # Keep only safe booleans in evidence preflight, and always write the redacted finding set.
    if findings:
        _write_findings(evidence, findings)
    (evidence/'preflight-summary.json').write_text(json.dumps({'pin_checks':checks,'service_rcs':checks_rc,
        'fixture_count':len(found),'parent_ok':True,'socket_absent':True,'parser_ok':True,
        'systemd_append_io_supported':True,'route_closure':route_summary},sort_keys=True))
    if findings:
        raise Hold('preflight')
    GATE_STATE['host_preflight_ok'] = True
    return checks


def installed_apparmor_sources_match():
    """Require live source files to be the exact package policy before deriving probes."""
    try:
        binding=json.loads((PKG/'binding.json').read_text(encoding='utf-8'))
        files=binding.get('installed_files')
        expected={
            '/etc/apparmor.d/abstractions/wpcaregrid-php-fpm-common':
                'apparmor/abstractions/wpcaregrid-php-fpm-common',
            '/etc/apparmor.d/wpcaregrid-nginx':'apparmor/wpcaregrid-nginx',
            '/etc/apparmor.d/wpcaregrid-php-fpm-production':'apparmor/wpcaregrid-php-fpm-production',
            '/etc/apparmor.d/wpcaregrid-php-cli-production-build':'apparmor/wpcaregrid-php-cli-production-build',
            '/etc/apparmor.d/wpcaregrid-php-cli-production-deploy':'apparmor/wpcaregrid-php-cli-production-deploy',
            '/etc/apparmor.d/wpcaregrid-php-cli-production-phase2b':'apparmor/wpcaregrid-php-cli-production-phase2b',
        }
        actual={target:source for target,source in files.items() if source.startswith('apparmor/')}
        if actual!=expected:
            return False
        for target,source in expected.items():
            package_path=PKG/source
            live_path=APPARMOR_DIR/pathlib.Path(target).relative_to('/etc/apparmor.d')
            for path in (package_path,live_path):
                info=os.lstat(path)
                if (not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode)
                        or (info.st_uid,info.st_gid)!=(0,0) or info.st_nlink!=1
                        or stat.S_IMODE(info.st_mode)!=0o644):
                    return False
            if sha(package_path)!=sha(live_path):
                return False
        return True
    except (OSError,ValueError,TypeError,AttributeError):
        return False


def validate_route_closure_evidence(path):
    """Require a root-only attestation tying provider and origin closure evidence."""
    try:
        st=os.lstat(path)
        parent=os.lstat(path.parent)
    except OSError:
        raise Hold('route-closure-evidence')
    if (not stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode)
            or (st.st_uid,st.st_gid)!=(0,0) or stat.S_IMODE(st.st_mode)!=0o600
            or st.st_nlink!=1 or st.st_size>16384):
        raise Hold('route-closure-metadata')
    if (path.parent!=ENVELOPE or not stat.S_ISDIR(parent.st_mode) or stat.S_ISLNK(parent.st_mode)
            or (parent.st_uid,parent.st_gid)!=(0,0) or stat.S_IMODE(parent.st_mode)!=0o700):
        raise Hold('route-closure-parent')
    try:
        with open(path,'rb') as source:
            data=source.read(16385)
        record=json.loads(data)
    except (OSError,ValueError,json.JSONDecodeError):
        raise Hold('route-closure-parse')
    fields={'schema','host','provider','route_closed','apex_dns_only','www_dns_only',
            'no_aaaa','no_load_balancer','no_tunnel','origin_explicit_404',
            'origin_app_upstreams','provider_export_sha256','origin_config_sha256'}
    if (not isinstance(record,dict) or set(record)!=fields or type(record.get('schema')) is not int or record.get('schema')!=1
            or record.get('host')!='stg1.wpcaregrid.com' or record.get('provider')!='cloudflare'
            or any(record.get(k) is not True for k in ('route_closed','apex_dns_only','www_dns_only',
                 'no_aaaa','no_load_balancer','no_tunnel','origin_explicit_404'))
            or type(record.get('origin_app_upstreams')) is not int or record.get('origin_app_upstreams')!=0
            or any(not isinstance(record.get(k),str) or not re.fullmatch(r'[0-9a-f]{64}',record[k])
                   for k in ('provider_export_sha256','origin_config_sha256'))):
        raise Hold('route-closure-values')
    return {'attested':True,'provider':'cloudflare','origin_app_upstreams':0,
            'provider_export_sha256':record['provider_export_sha256'],
            'origin_config_sha256':record['origin_config_sha256'],
            'attestation_sha256':sha(path)}


def required_inventory_roles(matrix, profile, phase):
    spec = matrix['profiles'][profile]
    excluded = set(matrix['phases'][phase]['excluded_roles'])
    peer_roles = [role for role in spec['peer_roles'] if role not in excluded]
    required = [role for role in [spec['profile_role']] if role in matrix['role_units']] + peer_roles
    required += [role for role in matrix['role_required']
                 if matrix['role_required'][role] and role not in required and role not in excluded]
    return required


def capture_inventory(pkg, matrix_path, verifier, matrix, profile, boot, evidence, label):
    out=evidence/(label+'.json'); err=evidence/(label+'.stderr')
    set_phase(label+'.capture')
    p=run(['/usr/bin/python3','-B',str(pkg/'acceptance/collect-peers.py'),str(matrix_path)],out=out,err=err,timeout=90)
    set_phase(label+'.validate')
    if p.returncode!=0 or os.lstat(err).st_size!=0: raise Hold('collector')
    inv=read_json(out)
    mhash=sha(matrix_path)
    required=required_inventory_roles(matrix,profile,'post')
    verdict=verifier.Verdict()
    set_phase(label+'.verifier-check')
    verifier.check_inventory(verdict,matrix,inv,label,required,'post',mhash,boot)
    if verdict.failures or inv.get('complete') is not True or inv.get('scans',0)<2 or inv.get('matrix_sha256')!=mhash or inv.get('boot_id','').replace('-','')!=boot: raise Hold('inventory-check')
    return inv, verifier.identity(inv), p.returncode


def pick_peers(inv, matrix, spec):
    set_phase(CURRENT_PHASE.rsplit('.', 1)[0]+'.pick-peers')
    answer={}
    for role in spec['peer_roles']:
        unit=matrix['role_units'].get(role)
        candidates=[p for p in inv['processes'] if p.get('unit')==unit and 33 in p.get('uids',[])]
        if not candidates: raise Hold('peer-missing')
        answer[role]=[min(candidates,key=lambda p:p['pid'])['pid']]
    return answer


def wait_sender_ready(unit, nonce, evidence):
    deadline=time.monotonic()+20
    log=evidence/(unit+'.journal')
    while time.monotonic()<deadline:
        p=run(['/usr/bin/journalctl','--unit',unit+'.service','--no-pager','--output=cat'],out=log,err=evidence/(unit+'.journal.err'),timeout=10)
        # journalctl invocation uses exclusive evidence files; remove only our own generated poll file before next read.
        lines=[]
        if p.returncode==0:
            try: lines=(log.read_text(errors='replace').splitlines())
            except OSError: pass
        ready=None
        for line in lines:
            if line.startswith('READY '):
                m=re.fullmatch(r'READY (/tmp/wpcg-probe-'+re.escape(nonce)+r'/scm\.sock) (wpcg-probe-'+re.escape(nonce)+r') v4=(none|[0-9]+) v6=(none|[0-9]+)',line)
                if m: ready=m.groups(); break
        if ready:
            for target in (log,evidence/(unit+'.journal.err')):
                try: target.unlink()
                except FileNotFoundError: pass
            path,abstract,v4,v6=ready
            tcp={'AF_INET':['127.0.0.1',int(v4)]} if v4!='none' else {}
            if v6!='none': tcp['AF_INET6']=['::1',int(v6)]
            return {'scm_socket':path,'abstract':abstract,'tcp':tcp}
        for target in (log,evidence/(unit+'.journal.err')):
            try: target.unlink()
            except FileNotFoundError: pass
        time.sleep(0.25)
    raise Hold('sender-ready')


def start_sender(nonce,evidence,mode):
    unit='wpcg-g2-'+nonce+'-sender-'+mode
    if command_ok(['/usr/bin/systemctl','is-active','--quiet',unit+'.service'])==0: raise Hold('sender-unit-existing')
    p=run(['/usr/bin/systemd-run','--quiet','--collect','--unit='+unit,'-p','User=www-data','-p','PrivateTmp=no',
           '/usr/bin/python3','-I','-B',str(SENDER),nonce,'/home/wpcg-fixture/canary'],
          out=evidence/(unit+'.start.stdout'),err=evidence/(unit+'.start.stderr'),timeout=20)
    if p.returncode!=0: raise Hold('sender-start')
    return unit


def wait_sender_end(unit, nonce, evidence, timeout=135):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        rc,state=unit_state(unit+'.service')
        if rc!=0 or state in ('inactive','failed','dead','not-found'):
            temp=pathlib.Path('/tmp')/('wpcg-probe-'+nonce)
            if os.path.lexists(temp): raise Hold('sender-temp-left')
            return
        time.sleep(0.5)
    raise Hold('sender-timeout')


def launch_probe(pkg,matrix_text,profile,mode,env,confined,out,err):
    if not system_manager_is_unconfined(): raise Hold('system-manager-apparmor-label')
    out=pathlib.Path(out); err=pathlib.Path(err)
    launcher_err=err.with_name(err.name+'.systemd-run')
    outputs=(out,err,launcher_err)
    identities=[]
    for path in outputs:
        identities.append(_create_probe_output(path))
    if len(set(identities))!=len(identities): raise Hold('probe-output-alias')
    unit='wpcg-g2-probe-'+profile.replace('wpcaregrid-','')+'-'+mode+'-'+secrets.token_hex(8)
    unit_rc=command_ok(['/usr/bin/systemctl','is-active','--quiet',unit+'.service'])
    if unit_rc not in (3,4): raise Hold('probe-unit-existing')
    args=['/usr/bin/systemd-run','--quiet','--wait','--collect','--unit='+unit,
          '-p','TimeoutStartSec=10s','-p','RuntimeMaxSec=75s','-p','TimeoutStopSec=5s',
          '-p','User=www-data','-p','PrivateTmp=no','-p','NoNewPrivileges=yes',
          '-p','StandardInput=file:/home/wpcg-fixture/canary',
          '-p','StandardOutput=append:'+str(out),'-p','StandardError=append:'+str(err)]
    if confined: args += ['-p','AppArmorProfile='+profile+'-probe']
    args += ['/usr/bin/python3','-I','-S','-B','-c',(pkg/'acceptance/probe.py').read_text(),mode,matrix_text,profile,json.dumps(env,separators=(',',':'),sort_keys=True)]
    try:
        with _open_probe_output_for_parent(launcher_err,identities[2]) as parent_err:
            p=subprocess.run(args,stdout=subprocess.DEVNULL,stderr=parent_err,timeout=90,check=False)
    except subprocess.TimeoutExpired:
        # RuntimeMaxSec/TimeoutStopSec bound the transient child; never parse its
        # files after a wait timeout because it may still hold the append FDs.
        raise Hold('probe-timeout')
    except OSError:
        raise Hold('probe-launch')
    for path,identity in zip(outputs,identities): _verify_probe_output(path,identity)
    return p.returncode


def start_sibling(pkg,matrix_path,evidence,on_started=None):
    if os.path.lexists(SOCKET): raise Hold('sibling-socket-before')
    unit='wpcg-g2-sibling-'+secrets.token_hex(16)
    unit_service=unit+'.service'
    # Evidence files are exclusive-create. Include this invocation's unit nonce
    # so the build and deploy CLI listeners can share one run directory.
    evidence_nonce=unit[len('wpcg-g2-sibling-'):]
    unit_rc=command_ok(['/usr/bin/systemctl','is-active','--quiet',unit_service])
    if unit_rc==0: raise Hold('sibling-unit-existing')
    if unit_rc not in (3,4): raise Hold('sibling-unit-state')
    try:
        p=run(['/usr/bin/systemd-run','--quiet','--collect','--unit='+unit,'--property=RuntimeMaxSec=600','--property=Type=exec',
               '/usr/bin/python3','-I','-B',str(pkg/'acceptance/sibling-listener.py'),str(matrix_path),'--seconds','600'],
              out=evidence/f'sibling-start-{evidence_nonce}.stdout',
              err=evidence/f'sibling-start-{evidence_nonce}.stderr',timeout=20)
    except (OSError,subprocess.TimeoutExpired):
        # The unit state is ambiguous. No ownership callback was made, so leave
        # any late/foreign unit untouched and fail closed for operator review.
        raise Hold('sibling-start')
    if p.returncode!=0: raise Hold('sibling-start')
    # Ownership starts only after this exact systemd-run invocation confirms success.
    # On spawn error, timeout, or nonzero status, leave any same-name/late unit alone.
    SIBLING_UNITS.append(unit_service)
    if on_started is not None: on_started(unit_service)
    deadline=time.monotonic()+8
    while time.monotonic()<deadline:
        if os.path.exists(SOCKET) and stat.S_ISSOCK(os.lstat(SOCKET).st_mode): return
        time.sleep(0.1)
    raise Hold('sibling-ready')


def stop_sibling(unit_service):
    if not isinstance(unit_service,str) or not re.fullmatch(r'wpcg-g2-sibling-[0-9a-f]{32}\.service',unit_service):
        return False
    command_ok(['/usr/bin/systemctl','stop',unit_service],timeout=30)
    deadline=time.monotonic()+10
    while time.monotonic()<deadline:
        if sibling_gone((unit_service,)): return True
        time.sleep(0.1)
    return False


def sibling_gone(units=None):
    # Check only nonce unit names this invocation successfully started. Never
    # stop the legacy shared unit. Its state is still a pre/postcondition: active
    # means another actor may own the canary and this run must HOLD.
    legacy_rc=command_ok(['/usr/bin/systemctl','is-active','--quiet','wpcg-sibling-canary.service'])
    if legacy_rc not in (3,4): return False
    names=tuple(SIBLING_UNITS if units is None else units)
    if any(not isinstance(name,str) or not re.fullmatch(r'wpcg-g2-sibling-[0-9a-f]{32}\.service',name)
           for name in names):
        return False
    for name in names:
        rc=command_ok(['/usr/bin/systemctl','is-active','--quiet',name])
        if rc not in (3,4): return False
    return not os.path.lexists(SOCKET)


def unload_probe(path):
    state=probe_profile_state(path)
    if state is None: return False
    if not state: return True
    rc=command_ok(['/usr/sbin/apparmor_parser','-R',str(path)],timeout=30)
    return rc==0 and probe_profile_state(path) is False


def probe_profile_state(path):
    label=pathlib.Path(path).name
    if not label.endswith('.profile'): return None
    label=label[:-len('.profile')]
    try:
        lines=pathlib.Path('/sys/kernel/security/apparmor/profiles').read_text(errors='replace').splitlines()
    except OSError:
        return None
    return any(line.startswith(label+' (') for line in lines)


def _remove_created_partial_profile(path, identity):
    """Unlink only this run's exact root-owned 0600 partial profile, if unloaded."""
    parent=pathlib.Path(path).parent
    if not ACTIVE_EVIDENCE or parent!=pathlib.Path(ACTIVE_EVIDENCE): return False
    try:
        parent_st=os.lstat(parent)
    except OSError:
        return False
    if (stat.S_ISLNK(parent_st.st_mode) or not stat.S_ISDIR(parent_st.st_mode)
            or (parent_st.st_uid,parent_st.st_gid)!=PROBE_PROFILE_OWNER
            or stat.S_IMODE(parent_st.st_mode)!=0o700): return False
    try:
        current=os.lstat(path)
    except FileNotFoundError:
        return True
    if (not stat.S_ISREG(current.st_mode) or current.st_nlink!=1
            or (current.st_dev,current.st_ino)!=identity
            or (current.st_uid,current.st_gid)!=PROBE_PROFILE_OWNER
            or stat.S_IMODE(current.st_mode)!=0o600):
        return False
    if probe_profile_state(path) is not False:
        return False
    try:
        if probe_profile_state(path) is not False: return False
        os.unlink(path)
        return True
    except OSError:
        return False


def add_probe_self_stat_rule(profile_bytes):
    """Add one exact owner-restricted rule to bounded derived-profile bytes."""
    if (not isinstance(profile_bytes,bytes) or len(profile_bytes)>2_000_000
            or not profile_bytes.endswith(b'}\n') or PROBE_SELF_STAT_RULE in profile_bytes):
        raise Hold('derive-profile-output')
    return profile_bytes[:-2]+PROBE_SELF_STAT_RULE+b'}\n'


def derive_probe_profile(src, profile_path, stderr_path, derive_script):
    """Derive the pinned profile and add only its owner-restricted self-stat read."""
    created_identity=None
    try:
        with open(src,'rb') as inp,open(stderr_path,'xb') as err:
            proc=subprocess.run(['/usr/bin/python3','-B',str(derive_script)],
                                stdin=inp,stdout=subprocess.PIPE,stderr=err,check=False)
        if proc.returncode!=0:
            raise Hold('derive-profile')
        # The probe binds its own PID lifetime in JSON. AppArmor resolves
        # /proc/self/stat to @{PROC}/@{pid}/stat; owner scopes this to same-UID
        # proc entries, while the inherited deny-ptrace policy remains unchanged.
        derived=add_probe_self_stat_rule(proc.stdout)
        nofollow=getattr(os,'O_NOFOLLOW',None)
        if nofollow is None: raise Hold('derive-artifact-nofollow-unavailable')
        try:
            fd=os.open(profile_path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|nofollow|os.O_CLOEXEC,0o600)
        except FileExistsError:
            raise Hold('derive-artifact-exists')
        except OSError:
            raise Hold('derive-artifact-create')
        try:
            created=os.fstat(fd)
            created_identity=(created.st_dev,created.st_ino)
            if (not stat.S_ISREG(created.st_mode) or created.st_nlink!=1
                    or (created.st_uid,created.st_gid)!=PROBE_PROFILE_OWNER
                    or stat.S_IMODE(created.st_mode)!=0o600):
                raise Hold('derive-artifact-metadata')
            with os.fdopen(fd,'wb',closefd=False) as out:
                out.write(derived)
                out.flush()
        finally:
            os.close(fd)
    except Exception:
        if created_identity is not None and not _remove_created_partial_profile(profile_path,created_identity):
            raise Hold('derive-artifact-cleanup')
        raise
    return 0


def stale_profile_absent():
    """Never remove a previous run's artifact; refuse if it has reappeared."""
    return not os.path.lexists(STALE_PARTIAL_PROFILE)


def load_probe_profile(path):
    rc=command_ok(['/usr/sbin/apparmor_parser','-r',str(path)],timeout=45)
    state=probe_profile_state(path)
    if rc==0 and state is True: return True
    if state is True:
        if not unload_probe(path): raise Hold('probe-load-cleanup')
        raise Hold('probe-load')
    if state is None: raise Hold('probe-load-state')
    raise Hold('probe-load')


def audit_journal_argv(boot, since, until):
    """Capture both kernel and audit transports; never only the kernel printk view."""
    return ['/usr/bin/journalctl','-o','json','--no-pager','--boot',boot,
            '--since','@'+str(since),'--until','@'+str(until),
            '_TRANSPORT=kernel','+','_TRANSPORT=audit']


def aggregate_failure_code(text):
    """Return only a strict aggregate cause token from the verifier output, else 'verifier'."""
    for line in text.splitlines():
        match=re.fullmatch(r'AGGREGATE_CAUSE=([a-z0-9-]{1,64})(?: .*)?',line)
        if match:
            return match.group(1)
    return 'verifier'


def lower_assurance_record(verifier_rc, stdout_text, stderr_text):
    """Return the pinned verifier's exact 1.0.30 lower-assurance record, or None.

    Only the exact candidate shape is accepted: rc=1, exactly one candidate line, exactly one
    matching aggregate cause, a closed reason set and the verifier's own count/state
    invariants. Anything else returns None so the caller keeps the ordinary hard-failure
    classification instead of mislabelling a result. This function never supplies the
    acknowledgment and never changes a verdict.
    """
    if verifier_rc != 1:
        return None
    candidates=[match for match in
                (LOWER_ASSURANCE_CANDIDATE_LINE.fullmatch(line.strip())
                 for line in stdout_text.splitlines()) if match is not None]
    aggregates=[match for match in
                (LOWER_ASSURANCE_AGGREGATE_LINE.fullmatch(line.strip())
                 for line in stdout_text.splitlines()) if match is not None]
    if len(candidates)!=1 or len(aggregates)!=1:
        return None
    reasons_text, missing, lexical, ptrace, evidence_version, captured = candidates[0].groups()
    reasons=reasons_text.split(',')
    if (not reasons or len(reasons)!=len(set(reasons))
            or any(reason not in LOWER_ASSURANCE_REASONS for reason in reasons)):
        return None
    cause, aggregate_missing, aggregate_captured = aggregates[0].groups()
    if cause not in LOWER_ASSURANCE_CAUSES:
        return None
    missing=int(missing); lexical=int(lexical); captured=int(captured)
    if missing!=int(aggregate_missing) or captured!=int(aggregate_captured):
        return None
    # The verifier sets the audit-coverage aggregate only for missing bindings; a lexical- or
    # prior-only candidate has zero missing bindings. A mismatch is not a candidate shape.
    if (cause=='audit-coverage')!=(missing>0):
        return None
    if cause=='lexical-symlink-binding' and 'lexical-symlink-binding' not in reasons:
        return None
    if cause=='prior-package-version' and (
            'prior-package-version' not in reasons or 'lexical-symlink-binding' in reasons):
        return None
    if (ptrace=='unproven')!=('ptrace-attribution-unproven' in reasons):
        return None
    if (lexical>0)!=('lexical-symlink-binding' in reasons):
        return None
    required=[line.strip()[len(LOWER_ASSURANCE_ACK_REQUIRED):] for line in stderr_text.splitlines()
              if line.strip().startswith(LOWER_ASSURANCE_ACK_REQUIRED)]
    if len(required)!=1 or not LOWER_ASSURANCE_ACK_PAYLOAD.fullmatch(required[0]):
        return None
    return {'status':'candidate','aggregate_cause':cause,'reasons':sorted(set(reasons)),
            'missing':missing,'lexical':lexical,'captured':captured,'ptrace':ptrace,
            'evidence_version':evidence_version,'ack_required':True,
            'ack_sha256':hashlib.sha256(required[0].encode('utf-8')).hexdigest()}


def summarize_audit_coverage(results):
    """The exact lower-assurance causes the run recorded; never a pass or waiver label."""
    records=[item['lower_assurance'] for item in results if item.get('lower_assurance')]
    if not records:
        return {'status':'none','aggregate_causes':[],'reasons':[],'profiles':[]}
    return {'status':'hold',
            'aggregate_causes':sorted({record['aggregate_cause'] for record in records}),
            'reasons':sorted({reason for record in records for reason in record['reasons']}),
            'profiles':[item['profile'] for item in results if item.get('lower_assurance')]}


def original_exec_check(profile, evidence, boot):
    t0=time.time_ns()
    p=run(['/usr/bin/systemd-run','--quiet','--wait','--collect','--pipe','-p','User=www-data','-p','NoNewPrivileges=yes',
           '-p','AppArmorProfile='+profile,'/usr/bin/python3','--version'],
          out=evidence/(profile+'-original-exec.stdout'),err=evidence/(profile+'-original-exec.stderr'),timeout=30)
    t1=time.time_ns()
    time.sleep(1)
    audit=evidence/(profile+'-original-exec-audit.jsonl')
    since=max(0,t0//1_000_000_000-1); until=t1//1_000_000_000+2
    a=run(audit_journal_argv(boot,since,until),out=audit,err=evidence/(profile+'-original-exec-audit.stderr'),timeout=30)
    found=False
    if p.returncode!=0 and a.returncode==0:
        for line in audit.read_text(errors='replace').splitlines():
            try: row=json.loads(line)
            except json.JSONDecodeError: continue
            msg=row.get('MESSAGE','')
            if isinstance(msg,str) and 'apparmor="DENIED"' in msg and 'operation="exec"' in msg and f'profile="{profile}"' in msg and 'name="/usr/bin/python3"' in msg:
                found=True
    return p.returncode, found


def audit_capture_meta(text, sha, boot, profile, package_version, since, until, captured_ns,
                       returncode, lifetime_start_ns, lifetime_end_ns, verifier):
    """Build the redacted provenance sidecar and return (meta, hard problems)."""
    summary = verifier.audit_capture_summary(text, boot, profile + '-probe')
    meta = {
        'schema': verifier.AUDIT_CAPTURE_SCHEMA,
        'package_version': package_version,
        'profile': profile,
        'boot_id': boot,
        'since_epoch': since,
        'until_epoch': until,
        'captured_ns': captured_ns,
        'journalctl_returncode': returncode,
        'audit_sha256': sha,
        'summary': summary,
        'complete': True,
        'reason_codes': [],
    }
    problems = verifier.audit_capture_problems(
        meta, text, sha, boot, profile, lifetime_start_ns, lifetime_end_ns)
    meta['complete'] = not problems
    meta['reason_codes'] = list(problems)
    return meta, problems


def write_audit_meta(path, meta):
    """Write the provenance sidecar exclusively with root-only mode."""
    nofollow = getattr(os, 'O_NOFOLLOW', None)
    if nofollow is None:
        raise Hold('audit-capture-meta')
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | nofollow, 0o600)
    except OSError:
        raise Hold('audit-capture-meta') from None
    try:
        os.fchmod(fd, 0o600)
        payload = json.dumps(meta, sort_keys=True, separators=(',', ':')).encode('ascii')
        with os.fdopen(fd, 'wb', closefd=True) as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        try: os.close(fd)
        except OSError: pass
        try: os.unlink(path)
        except OSError: pass
        raise
    try:
        st = os.lstat(path)
    except OSError:
        raise Hold('audit-capture-meta') from None
    if (not stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode)
            or (st.st_uid, st.st_gid) != (0, 0)
            or stat.S_IMODE(st.st_mode) != 0o600 or st.st_nlink != 1):
        raise Hold('audit-capture-meta')


def capture_audit(name, evidence, boot, confined, verifier):
    """Capture the kernel journal and require a complete, hash-bound provenance sidecar."""
    start_ns, end_ns = confined['started_ns'], confined['ended_ns']
    since = max(0, start_ns // 1_000_000_000 - 1)
    until = end_ns // 1_000_000_000 + 2
    audit = evidence / (name + '-audit.jsonl')
    p_audit = run(audit_journal_argv(boot, since, until),
                  out=audit, err=evidence / (name + '-audit.stderr'), timeout=60)
    if p_audit.returncode != 0:
        raise Hold('audit-capture')
    try:
        st = os.lstat(audit)
        if (not stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode)
                or (st.st_uid, st.st_gid) != (0, 0)
                or stat.S_IMODE(st.st_mode) != 0o600 or st.st_nlink != 1
                or st.st_size <= 0 or st.st_size > AUDIT_CAPTURE_MAX_BYTES):
            raise Hold('audit-capture-file')
        raw = audit.read_bytes()
        text = raw.decode('utf-8')
    except (OSError, UnicodeDecodeError):
        raise Hold('audit-capture-encoding')
    package_version = json.loads((PKG / 'binding.json').read_text(encoding='utf-8'))['package_version']
    meta, problems = audit_capture_meta(
        text, hashlib.sha256(raw).hexdigest(), boot, name, package_version, since, until,
        time.time_ns(), 0, start_ns, end_ns, verifier)
    meta_path = evidence / (name + '-audit-meta.json')
    write_audit_meta(meta_path, meta)
    if problems:
        raise Hold('audit-capture-incomplete')
    return audit, meta_path


def loaded_profile_state(label):
    """Return 'enforce' or 'complain' for one loaded profile label, else None."""
    try:
        lines = pathlib.Path('/sys/kernel/security/apparmor/profiles').read_text(
            errors='replace').splitlines()
    except OSError:
        return None
    states = {line.strip() for line in lines}
    for state in ('enforce', 'complain'):
        if label + ' (' + state + ')' in states:
            return state
    return None


def observed_waiver_pins():
    """Read the four observations an Nginx waiver requires. Never guesses or defaults."""
    observation = {'hostname': '', 'machine_id_sha256': '', 'profile_source_sha256': '',
                   'loaded_state': 'unknown'}
    try:
        observation['hostname'] = subprocess.run(
            ['/usr/bin/hostname', '-f'], stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, check=False).stdout.decode(errors='replace').strip()
    except OSError:
        observation['hostname'] = ''
    for field, path in (('machine_id_sha256', NGINX_OWNER_WAIVER['machine_id_path']),
                        ('profile_source_sha256', NGINX_OWNER_WAIVER['profile_source_path'])):
        try:
            observation[field] = sha(path)
        except OSError:
            observation[field] = ''
    observation['loaded_state'] = loaded_profile_state(NGINX_OWNER_WAIVER['profile']) or 'unknown'
    return observation


def waiver_pin_problems(profile, verifier_rc, observation):
    """The exact pin checks that fail for the Nginx waiver; empty means it may be applied.

    ``verifier_rc`` must be the verifier's own non-PASS result that carried the
    OWNER_NGINX_WAIVER_CANDIDATE line (1 = audit-gap-only failures, 3 = unproven-only). A strict
    PASS (0), a 1.0.22 relaxed candidate (4), a relaxed pass (5) or the waiver code itself (6) can
    never be re-classified here.
    """
    if not isinstance(observation, dict):
        return ['candidate-only', 'host-pin', 'machine-id-pin', 'profile-source-pin',
                'profile-state-pin']
    problems = []
    if profile != NGINX_OWNER_WAIVER['profile'] or verifier_rc not in (1, 3):
        problems.append('candidate-only')
    if observation.get('hostname') != NGINX_OWNER_WAIVER['hostname']:
        problems.append('host-pin')
    if observation.get('machine_id_sha256') != NGINX_OWNER_WAIVER['machine_id_sha256']:
        problems.append('machine-id-pin')
    if observation.get('profile_source_sha256') != NGINX_OWNER_WAIVER['profile_source_sha256']:
        problems.append('profile-source-pin')
    if observation.get('loaded_state') != NGINX_OWNER_WAIVER['loaded_state']:
        problems.append('profile-state-pin')
    return problems


def read_verifier_output(path, cap=1_048_576):
    """Bounded text of one preserved verifier output file; empty when unreadable."""
    try:
        return pathlib.Path(path).read_text(encoding='utf-8', errors='replace')[:cap]
    except OSError:
        return ''


def candidate_counts(text):
    """The verifier's own candidate counts, or None unless exactly one candidate line."""
    matches = [WAIVER_CANDIDATE_LINE.fullmatch(line.strip()) for line in text.splitlines()]
    matches = [match for match in matches if match is not None]
    if len(matches) != 1:
        return None
    return (int(matches[0].group(1)), int(matches[0].group(2)), int(matches[0].group(3)))


def ack_payload_from_stderr(text):
    """Return the single exact --owner-nginx-waiver payload the verifier printed, else None."""
    found = [line.strip()[len(WAIVER_ACK_REQUIRED):] for line in text.splitlines()
             if line.strip().startswith(WAIVER_ACK_REQUIRED)]
    if len(found) != 1 or not WAIVER_ACK_PAYLOAD.fullmatch(found[0]):
        return None
    return found[0]


def verifier_argv(name, evidence, ack=None):
    """The pinned verifier argv for one profile's preserved evidence, optionally owner-confirmed."""
    argv = ['/usr/bin/python3', '-B', str(PKG / 'acceptance/verify-acceptance.py'),
            str(PKG / 'acceptance/matrix.json'), name, 'post',
            str(evidence / (name + '-baseline.json')),
            str(evidence / (name + '-confined.json')),
            str(evidence / (name + '-inventory-before.json')),
            str(evidence / (name + '-inventory-after.json')),
            str(evidence / (name + '-audit.jsonl')),
            str(evidence / (name + '-audit-meta.json'))]
    if ack is not None:
        argv.append(WAIVER_ACK_PREFIX + ack)
    return argv


def nginx_owner_waiver(name, verifier_rc, evidence, observation=None):
    """Apply the owner-approved, host-pinned Nginx waiver to one candidate result, or refuse.

    The verifier has already classified the evidence: profile is nginx, every failure is an
    audit-gap line and every UNPROVEN check is one of the Nginx profile's own declared optional
    checks. This function adds the host binding (hostname, machine-id hash, installed profile hash,
    loaded enforce state) and re-submits the verifier's own evidence-bound acknowledgment to the
    same preserved evidence. It succeeds only on rc=6 with the verifier's explicit
    OWNER_WAIVED_NGINX_AUDIT line. No probe re-runs, no record is reclassified, and nothing is
    repaired. Returns ``{'applied': bool, 'problems': [code, ...], 'record': {...}}``; a refusal
    keeps the profile's ordinary non-PASS status and therefore the ordinary gate behaviour.
    """
    observation = observed_waiver_pins() if observation is None else observation
    if not isinstance(observation, dict):
        observation = {}
    record = {'code': NGINX_OWNER_WAIVER['code'], 'profile': name,
              'hostname': str(observation.get('hostname', ''))[:255],
              'machine_id_sha256': str(observation.get('machine_id_sha256', ''))[:64],
              'profile_source_sha256': str(observation.get('profile_source_sha256', ''))[:64],
              'loaded_state': str(observation.get('loaded_state', ''))[:16],
              'unproven': 0, 'missing': 0, 'captured': 0, 'ack_sha256': ''}
    problems = waiver_pin_problems(name, verifier_rc, observation)
    counts = candidate_counts(read_verifier_output(evidence / (name + '-verifier.stdout')))
    if counts is None:
        problems.append('candidate-output')
    else:
        record['unproven'], record['missing'], record['captured'] = counts
    payload = ack_payload_from_stderr(read_verifier_output(evidence / (name + '-verifier.stderr')))
    if payload is None:
        problems.append('ack-payload')
    if problems:
        return {'applied': False, 'problems': sorted(set(problems)), 'record': record}
    # The acknowledgment is evidence-bound, so it is only valid for these exact bytes.
    try:
        confirmed = run(verifier_argv(name, evidence, ack=payload),
                        out=evidence / (name + '-verifier-waiver.stdout'),
                        err=evidence / (name + '-verifier-waiver.stderr'), timeout=60)
    except (OSError, subprocess.SubprocessError):
        return {'applied': False, 'problems': ['waiver-evidence'], 'record': record}
    text = read_verifier_output(evidence / (name + '-verifier-waiver.stdout'))
    acknowledged = any(line.startswith(WAIVER_ACKNOWLEDGED) for line in text.splitlines())
    waived_pass = any(line.startswith(WAIVER_PASS_LINE) for line in text.splitlines())
    strict_consistent = any(line.startswith('EVIDENCE-CONSISTENT') for line in text.splitlines())
    if (confirmed.returncode != 6 or not acknowledged or not waived_pass or strict_consistent):
        return {'applied': False, 'problems': ['waiver-ack-mismatch'], 'record': record}
    record['ack_sha256'] = hashlib.sha256(payload.encode('utf-8')).hexdigest()
    return {'applied': True, 'problems': [], 'record': record}


def write_waiver_record(evidence, record):
    """Persist the waiver decision next to the evidence; failure to write is not a pass."""
    try:
        path = evidence / 'nginx-owner-waiver.json'
        path.write_text(json.dumps(record, sort_keys=True, separators=(',', ':')), encoding='utf-8')
        os.chmod(path, 0o600)
        return True
    except OSError:
        return False


def profile_run(name,matrix_text,matrix,verifier,boot,evidence):
    result={'profile':name,'status':'HOLD','inventory_before_rc':-1,'baseline_rc':-1,'confined_rc':-1,'inventory_after_rc':-1,'verifier_rc':-1,
            'sibling_required':name in ('wpcaregrid-php-cli-production-build','wpcaregrid-php-cli-production-deploy','wpcaregrid-php-cli-production-phase2b'),
            'sibling_cleanup_ok':True,'probe_unloaded':False,'original_exec_check':True,'failure_code':'none',
            'owner_waiver':None,'lower_assurance':None}
    spec=matrix['profiles'][name]
    before,signature,rc=capture_inventory(PKG,PKG/'acceptance/matrix.json',verifier,matrix,name,boot,evidence,name+'-inventory-before')
    result['inventory_before_rc']=rc
    set_phase(name+'.inventory_before.pick-peers')
    peers=pick_peers(before,matrix,spec)
    # One unique nonce and sender for each baseline/confined invocation.
    N=name.replace('wpcaregrid-','').replace('php-','').replace('-','')+secrets.token_hex(3)
    profile_path=evidence/(name+'-probe.profile')
    loaded=False; load_attempted=False; sibling_unit=None; fpm_unit=None; sender=None; sender_nonce=None
    start_ns=time.time_ns()
    try:
        set_phase(name+'.setup')
        def own_fpm(unit):
            nonlocal fpm_unit
            fpm_unit = unit
        start_fpm(evidence, own_fpm)
        if result['sibling_required']:
            # Cleanup is armed only after systemd-run reports that this invocation
            # successfully created its nonce unit. Failed/late starts remain untouched.
            def own_sibling(unit_service):
                nonlocal sibling_unit
                sibling_unit=unit_service
            start_sibling(PKG,PKG/'acceptance/matrix.json',evidence,own_sibling)
        for mode in ('baseline','confined'):
            set_phase(name+'.'+mode+'.sender-start')
            nonce=N+('b' if mode=='baseline' else 'c')
            sender_nonce=nonce
            sender=start_sender(nonce,evidence,mode)
            env=wait_sender_ready(sender,nonce,evidence)
            env['peers']=peers
            env['scm_socket']=env.pop('scm_socket')
            # baseline then derived-profile confined run
            if mode=='confined':
                set_phase(name+'.confined.derive-profile')
                src=pathlib.Path('/etc/apparmor.d')/pathlib.Path(spec['file']).name
                derive_probe_profile(src,profile_path,evidence/(name+'-derive.stderr'),PKG/'acceptance/derive-probe-profile.py')
                load_attempted=True
                loaded=load_probe_profile(profile_path)
            probe_out=evidence/(name+'-'+mode+'.json'); probe_err=evidence/(name+'-'+mode+'.stderr')
            set_phase(name+'.'+mode+'.probe')
            rc_probe=launch_probe(PKG,matrix_text,name,mode,env,mode=='confined',probe_out,probe_err)
            result['baseline_rc' if mode=='baseline' else 'confined_rc']=rc_probe
            # Sender must exit naturally so its pinned finally removes its /tmp socket tree.
            wait_sender_end(sender,nonce,evidence,timeout=135)
            sender=None; sender_nonce=None
            if rc_probe!=0: raise Hold('probe-command')
        if loaded:
            if not unload_probe(profile_path): raise Hold('probe-unload')
            loaded=False; load_attempted=False; result['probe_unloaded']=True
        if sibling_unit is not None:
            result['sibling_cleanup_ok']=stop_sibling(sibling_unit); sibling_unit=None
            if not result['sibling_cleanup_ok']: raise Hold('sibling-cleanup')
        if fpm_unit is not None:
            ok = stop_fpm(fpm_unit)
            result['sibling_cleanup_ok'] = result['sibling_cleanup_ok'] and ok
            fpm_unit = None
            if not ok: raise Hold('fpm-canary-cleanup')
        end_ns=time.time_ns()
        set_phase(name+'.audit-capture')
        time.sleep(1)
        try:
            confined_doc=read_json(evidence/(name+'-confined.json'))
            audit,audit_meta=capture_audit(name,evidence,boot,confined_doc,verifier)
        except Hold:
            raise
        except Exception:
            raise Hold('audit-capture-probe')
        after,after_sig,rc_after=capture_inventory(PKG,PKG/'acceptance/matrix.json',verifier,matrix,name,boot,evidence,name+'-inventory-after')
        result['inventory_after_rc']=rc_after
        if signature!=after_sig: raise Hold('inventory-changed')
        # GO13 original-profile exec denial applies only where the matrix marks exec-python at original profile scope.
        original_scoped=any(c.get('probe_scope')=='original_profile' and c.get('id')=='exec-python' for c in spec['checks'])
        if original_scoped:
            orc,denied=original_exec_check(name,evidence,boot)
            result['original_exec_check']=bool(orc!=0 and denied)
            if not result['original_exec_check']: raise Hold('original-profile-exec')
        vout=evidence/(name+'-verifier.stdout'); verr=evidence/(name+'-verifier.stderr')
        set_phase(name+'.acceptance-verifier')
        vp=run(verifier_argv(name,evidence),out=vout,err=verr,timeout=60)
        result['verifier_rc']=vp.returncode
        stdout_text=read_verifier_output(vout); stderr_text=read_verifier_output(verr)
        lower=lower_assurance_record(vp.returncode,stdout_text,stderr_text)
        if lower is not None:
            # 1.0.30 lower-assurance audit coverage is a HOLD, never a PASS, relaxed pass or
            # waiver. The profile completed cleanly (probes, inventories, capture and unload all
            # succeeded) and every hard check passed, so it is safe to continue to the next
            # independent profile; the exact aggregate cause is recorded and preserved. The
            # --audit-coverage-ack payload is never supplied by this runner.
            result['status']='HOLD'
            result['failure_code']=lower['aggregate_cause']
            result['lower_assurance']=lower
            try:
                record_path=evidence/(name+'-lower-assurance.json')
                record_path.write_text(json.dumps(lower,sort_keys=True,separators=(',',':')),encoding='utf-8')
                os.chmod(record_path,0o600)
            except OSError:
                # A lower-assurance result is never reported without its written evidence record.
                result['lower_assurance']=None
                raise Hold('audit-coverage-record')
            return result
        if LOWER_ASSURANCE_MARKER in stdout_text or LOWER_ASSURANCE_ACK_REQUIRED in stderr_text:
            # Lower-assurance output that did not match the exact pinned candidate shape (wrong
            # return code, inconsistent counts, malformed acknowledgment, ...) is never allowed to
            # fall through to PASS, UNPROVEN, relaxed or waiver classification.
            raise Hold('verifier')
        if vp.returncode==3:
            # The pinned verifier returns 3 only for an unproven-only verdict; its hard failures return 1 first.
            result['status']='UNPROVEN'
            result['failure_code']='owner-ack-required'
            return result
        if vp.returncode==4:
            # An explicit owner-relaxed audit-coverage candidate: every hard check passed except
            # missing exact DENIED records. The profile completed cleanly (probes, inventories,
            # capture envelope and unload all succeeded), so it is safe to continue to the next
            # independent profile. It is NOT a PASS and NOT cleanup-eligible; the Owner must confirm
            # it offline with the exact evidence-bound acknowledgment printed by the verifier.
            result['status']='RELAXED_AUDIT_CANDIDATE'
            result['failure_code']='relaxed-audit-ack-required'
            return result
        if vp.returncode!=0:
            # Any other hard failure stops the sequence immediately; the preserved verifier output
            # still carries the aggregate cause when one was reported.
            raise Hold(aggregate_failure_code(stdout_text))
        result['status']='PASS'
        return result
    except Hold as exc:
        result['failure_code']=exc.code
        result['status']='HOLD'
        if exc.code == 'sibling-ready':
            result['sibling_cleanup_ok'] = False
        return result
    finally:
        if fpm_unit is not None:
            try: result['sibling_cleanup_ok'] = stop_fpm(fpm_unit) and result['sibling_cleanup_ok']
            except Exception: result['sibling_cleanup_ok'] = False
        if loaded or load_attempted:
            try: result['probe_unloaded']=unload_probe(profile_path)
            except Exception: result['probe_unloaded']=False
        if sibling_unit is not None:
            try: result['sibling_cleanup_ok']=stop_sibling(sibling_unit)
            except Exception: result['sibling_cleanup_ok']=False
        if sender is not None and sender_nonce is not None:
            # Let the pinned sender reach its documented 120-second timeout and its own finally cleanup.
            try: wait_sender_end(sender,sender_nonce,evidence,timeout=135)
            except Exception: pass


def collect_profile_results(matrix_text, matrix, verifier, boot, evidence, profiles=None):
    """Run every role; continue past lower-assurance, unproven and relaxed candidates.

    A lower-assurance audit-coverage HOLD (1.0.30), an unproven-only (rc=3) and a
    relaxed-audit-candidate (rc=4) profile all completed cleanly: every probe, inventory,
    capture envelope and unload succeeded and every hard check passed, so the next
    independent profile is safe to run and its evidence cannot be corrupted by it. A
    lower-assurance profile is recorded under its exact aggregate cause and stays HOLD; it
    is never a PASS, never waived and never cleanup-eligible. Any other hard HOLD stops
    immediately: shared fixtures or a systemic condition may be affected, and continuing is
    not provably safe. Cleanup never runs on a non-strict-PASS outcome.
    """
    results=[]; failed=''; unproven_seen=False; relaxed_seen=False; lower_causes=[]
    for profile in PROFILES if profiles is None else profiles:
        set_phase(profile+'.start')
        item=profile_run(profile,matrix_text,matrix,verifier,boot,evidence)
        results.append(item)
        if item['status']=='UNPROVEN':
            unproven_seen=True
            continue
        if item['status']=='RELAXED_AUDIT_CANDIDATE':
            relaxed_seen=True
            continue
        if item['status']=='OWNER_NGINX_WAIVER':
            # A host-pinned, owner-approved waiver counts as PASS for the revised gate only. It is
            # recorded under its own status, continues to the next independent profile, and never
            # suppresses an unproven/relaxed/lower-assurance result elsewhere.
            continue
        if item['status']=='HOLD' and item.get('lower_assurance') is not None:
            # 1.0.30 lower-assurance audit coverage: exact aggregate cause preserved, result stays
            # HOLD, no acknowledgment is supplied, and the next independent profile is collected.
            lower_causes.append(item['lower_assurance']['aggregate_cause'])
            continue
        if item['status']!='PASS':
            failed=item['failure_code']
            break
    if not failed:
        if unproven_seen:
            failed='owner-ack-required'
        elif relaxed_seen:
            failed='relaxed-audit-ack-required'
        elif lower_causes:
            failed=('audit-coverage' if 'audit-coverage' in lower_causes
                    else sorted(set(lower_causes))[0])
    return results, failed


def gate_passes(results):
    """Only five strict, fully cleaned profile results can pass."""
    return (len(results) == len(PROFILES)
            and [r.get('profile') for r in results] == PROFILES
            and all(r.get('status') == 'PASS' and r.get('verifier_rc') == 0
                    and not r.get('lower_assurance') and r.get('owner_waiver') is None
                    and r.get('probe_unloaded') is True
                    and r.get('sibling_cleanup_ok') is True
                    and r.get('original_exec_check') is True for r in results))


def cleanup_is_eligible(results, failed):
    return not failed and gate_passes(results)


def prepare_fixtures(evidence):
    # Verify the full package bytes/modes before invoking the mutating preparation.
    if (git_tree_oid(PKG) != EXPECTED['package_tree']
            or sha(PKG/'SHA256SUMS') != EXPECTED['sums']):
        raise Hold('preparation-package-pin')
    if not fpm_gone(): raise Hold('fpm-canary-before-preparation')
    for unit in ('php8.4-fpm.service', 'php8.5-fpm.service'):
        if command_ok(['/usr/bin/systemctl','is-active','--quiet',unit]) not in (3,4):
            raise Hold('fpm-real-service-active')
    p = run(['/usr/bin/python3', '-I', '-B', str(PKG/'acceptance/fixtures.py'),
             'create', str(PKG/'acceptance/matrix.json')],
            out=evidence/'fixture-prepare.stdout', err=evidence/'fixture-prepare.stderr', timeout=90)
    if p.returncode != 0: raise Hold('fixture-preparation-provenance-or-collision')


def fpm_gone(units=None):
    names = FPM_UNITS if units is None else units
    return (all(re.fullmatch(r'wpcg-g2-fpm-[0-9a-f]{32}\.service', n)
                and command_ok(['/usr/bin/systemctl','is-active','--quiet',n]) in (3,4)
                for n in names)
            and not any(os.path.lexists(p) for p in FPM_PATHS))


def start_fpm(evidence, on_started):
    if not fpm_gone(): raise Hold('fpm-canary-before')
    for service in ('php8.4-fpm.service', 'php8.5-fpm.service'):
        if command_ok(['/usr/bin/systemctl','is-active','--quiet',service]) not in (3,4):
            raise Hold('fpm-real-service-active')
    unit = 'wpcg-g2-fpm-' + secrets.token_hex(16)
    service = unit + '.service'
    if command_ok(['/usr/bin/systemctl','is-active','--quiet',service]) not in (3,4):
        raise Hold('fpm-unit-existing')
    proc = run(['/usr/bin/systemd-run','--quiet','--collect','--unit='+unit,
                '--property=RuntimeMaxSec=600','--property=Type=exec',
                '/usr/bin/python3','-I','-B',str(PKG/'acceptance/fpm-canary-listener.py')],
               out=evidence/(unit+'.stdout'), err=evidence/(unit+'.stderr'), timeout=20)
    if proc.returncode != 0: raise Hold('fpm-canary-start')
    FPM_UNITS.append(service)
    on_started(service)
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        ready = True
        for path in FPM_PATHS:
            try:
                st = os.lstat(path)
                if (not stat.S_ISSOCK(st.st_mode) or st.st_uid != 0 or st.st_gid != 0
                        or stat.S_IMODE(st.st_mode) != 0o666):
                    ready = False
                    break
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
                    client.settimeout(0.5)
                    client.connect(path)
                    data = b''
                    while len(data) <= len(FPM_BANNER):
                        chunk = client.recv(len(FPM_BANNER)+1-len(data))
                        if not chunk: break
                        data += chunk
                    if data != FPM_BANNER: raise Hold('fpm-canary-wrong-banner')
            except OSError:
                ready = False
        if ready: return
        time.sleep(0.1)
    raise Hold('fpm-canary-ready')


def stop_fpm(service):
    if not re.fullmatch(r'wpcg-g2-fpm-[0-9a-f]{32}\.service', service): return False
    command_ok(['/usr/bin/systemctl','stop',service],timeout=30)
    return fpm_gone((service,))


def main(argv=None):
    parser=argparse.ArgumentParser(description='Run the pinned 1.0.30 Gate 2 post acceptance.')
    parser.add_argument('--package-dir',required=True)
    parser.add_argument('--evidence-envelope',required=True)
    parser.add_argument('--route-closure-evidence',required=True)
    parser.add_argument('--permission-report',required=True)
    args=parser.parse_args(argv)
    if not verify_artifact_manifest(): raise Hold('orchestrator-pin')
    global PKG,ENVELOPE,ROUTE_CLOSURE_EVIDENCE,STALE_PARTIAL_PROFILE
    PKG=pathlib.Path(args.package_dir)
    ENVELOPE=pathlib.Path(args.evidence_envelope)
    ROUTE_CLOSURE_EVIDENCE=pathlib.Path(args.route_closure_evidence)
    # The external post-install mode-normalization report must bind the exact package and
    # runner trees before any preflight, listener, derived profile or probe.
    verify_permission_report(args.permission_report, ENVELOPE)
    STALE_PARTIAL_PROFILE=ENVELOPE/'acceptance-1.0.16-post-20261127T001334Z-795c9f'/'wpcaregrid-nginx-probe.profile'
    set_phase('startup.identity')
    if os.geteuid()!=0: raise Hold('not-root')
    if subprocess.run(['/usr/bin/hostname','-f'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL).stdout.decode().strip()!='stg1.wpcaregrid.com': raise Hold('host-identity')
    envelope_st=os.lstat(ENVELOPE)
    if not stat.S_ISDIR(envelope_st.st_mode) or stat.S_ISLNK(envelope_st.st_mode) or envelope_st.st_uid!=0 or envelope_st.st_gid!=0 or stat.S_IMODE(envelope_st.st_mode)!=0o700:
        raise Hold('evidence-envelope')
    os.umask(0o077)
    stamp=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())
    evidence=ENVELOPE/('acceptance-1.0.30-post-'+stamp+'-'+secrets.token_hex(3))
    os.mkdir(evidence,0o700)
    global ACTIVE_EVIDENCE
    ACTIVE_EVIDENCE=str(evidence)
    st=os.lstat(evidence)
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=0 or st.st_gid!=0 or stat.S_IMODE(st.st_mode)!=0o700: raise Hold('evidence-dir')
    set_phase('startup.matrix-read')
    matrix_path=PKG/'acceptance/matrix.json'; matrix_text=matrix_path.read_text(); matrix=json.loads(matrix_text)
    if set(matrix['profiles'])!=set(PROFILES): raise Hold('profile-set')
    # Bounded, idempotent self-repair of deterministic pinned preflight issues (sender harness),
    # rechecked before any probe. Never retries acceptance/probes or reclassifies audit evidence.
    prepare_fixtures(evidence)
    repair_preflight(evidence)
    # Collect every independent package/runner/permission/host/route prerequisite finding, then gate.
    package_ok=True
    service_preflight(matrix,evidence)
    set_phase('preflight.stale-profile-artifact')
    if not stale_profile_absent(): raise Hold('stale-profile-artifact-present')
    set_phase('preflight.boot-id')
    boot=pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip().replace('-','')
    vpath=PKG/'acceptance/verify-acceptance.py'
    set_phase('preflight.verifier-import')
    spec=importlib.util.spec_from_file_location('wpcg_gate2_verify',vpath)
    verifier=importlib.util.module_from_spec(spec); sys.modules[spec.name]=verifier; spec.loader.exec_module(verifier)
    results,failed=collect_profile_results(matrix_text,matrix,verifier,boot,evidence)
    cleanup_rc=-1; fixture_empty=False; socket_absent=False
    if cleanup_is_eligible(results,failed):
        if (not sibling_gone() or not fpm_gone()
                or any(probe_profile_state(evidence/(n+'-probe.profile')) is not False for n in PROFILES)):
            failed='sibling-left'
        else:
            set_phase('cleanup.fixture-remove')
            p=run(['/usr/bin/python3','-B',str(PKG/'acceptance/fixtures.py'),'remove',str(matrix_path)],out=evidence/'fixtures-remove.stdout',err=evidence/'fixtures-remove.stderr',timeout=90)
            cleanup_rc=p.returncode
            if p.returncode!=0: failed='fixture-cleanup'
            else:
                set_phase('cleanup.fixture-status')
                q=run(['/usr/bin/python3','-B',str(PKG/'acceptance/fixtures.py'),'status',str(matrix_path)],out=evidence/'fixtures-after.stdout',err=evidence/'fixtures-after.stderr',timeout=60)
                try: remaining=read_json(evidence/'fixtures-after.stdout')
                except Exception: remaining=['parse-error']
                fixture_empty=q.returncode==0 and remaining==[]
                socket_absent=not os.path.lexists(SOCKET)
                my=os.lstat('/run/mysqld'); parent=os.lstat(PARENT)
                if stat.S_ISLNK(my.st_mode) or not stat.S_ISDIR(my.st_mode) or my.st_uid!=105 or my.st_gid!=105 or stat.S_IMODE(my.st_mode)!=0o755: failed='mysqld-parent-after'
                if stat.S_ISLNK(parent.st_mode) or not stat.S_ISDIR(parent.st_mode) or parent.st_uid!=0 or parent.st_gid!=0 or stat.S_IMODE(parent.st_mode)!=0o755: failed='canary-parent-after'
                if not fixture_empty or not socket_absent: failed='fixture-zero-check'
    # Re-check at report time; do not reuse the pre-run absent value after a failed profile.
    socket_absent=sibling_gone() and fpm_gone()
    waived=[item['profile'] for item in results if item['status']=='OWNER_NGINX_WAIVER']
    strict=[item['profile'] for item in results if item['status']=='PASS']
    audit_coverage=summarize_audit_coverage(results)
    gate_ok=bool(not failed and gate_passes(results) and fixture_empty and socket_absent)
    if not gate_ok:
        gate_result='HOLD'
    elif waived:
        gate_result='PASS_WITH_OWNER_NGINX_WAIVER'
    else:
        gate_result='PASS'
    report={'phase':'acceptance-post','rc':0 if gate_ok else 1,
            'evidence_path':str(evidence),'package_pin_ok':GATE_STATE['package_pin_ok'],'fixture_pre_match':GATE_STATE['fixture_pre_match'],'host_preflight_ok':GATE_STATE['host_preflight_ok'],
            'permission_report_ok':GATE_STATE['permission_report_ok'],
            'profile_results':results,'fixture_cleanup_rc':cleanup_rc,'fixture_empty':fixture_empty,
            'sibling_socket_absent':socket_absent,'overall_pass':gate_ok,
            'gate_result':gate_result,'owner_nginx_waiver':bool(waived),
            'waived_profiles':waived,'strict_pass_profiles':strict,
            'audit_coverage':audit_coverage,
            'failure_code':failed or 'none','preflight_findings':list(PREFLIGHT_FINDINGS),
            'exception_metadata_written':False,
            'exception_phase':'none','exception_class':'none','exception_errno':None,
            'exception_thrower':None,'exception_thrower_truncated':False}
    print('__WPCG_ONESHOT_REPORT__:'+json.dumps(report,sort_keys=True,separators=(',',':')),flush=True)
    print('__WPCG_ONESHOT_DONE__',flush=True)
    return report['rc']

def report_gate_defaults():
    """Gate annotations for a report that produced no usable profile results."""
    return {'gate_result':'HOLD','owner_nginx_waiver':False,'waived_profiles':[],
            'strict_pass_profiles':[],
            'audit_coverage':{'status':'none','aggregate_causes':[],'reasons':[],'profiles':[]}}


def run_and_emit(main_fn=main, stream=None):
    """Top-level exception-to-report path, separated for local fake integration tests."""
    import sys as _sys
    output = stream if stream is not None else _sys.stdout
    try: rc=main_fn()
    except Hold as exc:
        report={'phase':'acceptance-post','rc':1,'evidence_path':ACTIVE_EVIDENCE,**GATE_STATE,
                'profile_results':[],'fixture_cleanup_rc':-1,'fixture_empty':False,
                'sibling_socket_absent':False,'overall_pass':False,**report_gate_defaults(),
                'failure_code':exc.code,
                'preflight_findings':list(PREFLIGHT_FINDINGS),
                'exception_metadata_written':False,'exception_phase':'none','exception_class':'none',
                'exception_errno':None,'exception_thrower':None,'exception_thrower_truncated':False}
        print('__WPCG_ONESHOT_REPORT__:'+json.dumps(report,sort_keys=True,separators=(',',':')),file=output,flush=True)
        print('__WPCG_ONESHOT_DONE__',file=output,flush=True)
        rc=1
    except Exception as exc:
        metadata = safe_exception_fields(exc, exc.__traceback__)
        metadata_written = write_exception_metadata(metadata)
        report={'phase':'acceptance-post','rc':2,'evidence_path':ACTIVE_EVIDENCE,**GATE_STATE,
                'profile_results':[],'fixture_cleanup_rc':-1,'fixture_empty':False,
                'sibling_socket_absent':False,'overall_pass':False,**report_gate_defaults(),
                'failure_code':'unhandled',
                'preflight_findings':list(PREFLIGHT_FINDINGS),
                'exception_metadata_written':metadata_written,'exception_phase':metadata['phase'],
                'exception_class':metadata['exception_class'],'exception_errno':metadata['errno'],
                'exception_thrower':metadata['thrower'],
                'exception_thrower_truncated':metadata['thrower_truncated']}
        print('__WPCG_ONESHOT_REPORT__:'+json.dumps(report,sort_keys=True,separators=(',',':')),file=output,flush=True)
        print('__WPCG_ONESHOT_DONE__',file=output,flush=True)
        rc=2
    return rc

if __name__=='__main__':
    raise SystemExit(run_and_emit())
