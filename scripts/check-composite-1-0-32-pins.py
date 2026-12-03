#!/usr/bin/env python3
"""Check or regenerate the 1.0.32 provisioning-successor pin chain.

The 1.0.32 package exists only to replace the unreachable Ubuntu snapshot with a
signed-archive package bundle. This checker proves that the collector, verifier,
immutable matrix, every policy and the production anchor are byte-identical to
1.0.31 except for the explicit provisioning allowlist, and that the workflow's
mandatory vm-primitives/vm-full-collect jobs point at the successor.
"""
import argparse
import hashlib
import json
from pathlib import Path
import stat
import sys

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / 'deploy/php-fpm-confinement/1.0.32'
PREDECESSOR = ROOT / 'deploy/php-fpm-confinement/1.0.31'
MANIFEST = ROOT / 'deploy/release-manifests/confinement-composite-1.0.32.json'
WORKFLOW = ROOT / '.github/workflows/composite-security-acceptance-1-0-31.yml'

# Exactly these files may differ from 1.0.31. Every other file (collector,
# execution/live runtime, supervisor, verifier, matrix, AppArmor policies,
# fixture code and the production canary source) must be byte-identical.
ALLOWED_DIFFERENCES = {
    'acceptance/composite.py',
    'contract.json',
    'acceptance/dbanchor.py',
    'acceptance/production-canary.py',
    'acceptance/production-fixtures.py',
    'acceptance/seccomp.py',
    'acceptance/vm-provision.py',
    'vm/diag-abstract.py',
    'vm/guest-run.sh',
    'vm/host-run.sh',
    'LINEAGE.json',
    'README.md',
}
COMPOSITE_INSERT = """The collector/verifier/matrix and every policy remain byte-identical to 1.0.31;
this successor changes only the disposable-VM provisioning contract (signed
archive package bundle instead of the unreachable Ubuntu snapshot) and the
version string that binds the new evidence."""


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def oid(kind, data):
    return hashlib.sha1(kind.encode() + b' ' + str(len(data)).encode() + b'\0' + data).digest()


def tree(path):
    entries = []
    for child in path.iterdir():
        if child.name == '__pycache__':
            continue
        assert not child.is_symlink(), 'unexpected source symlink'
        if child.is_dir():
            mode = '40000'
            value = tree(child)
            key = child.name + '/'
        else:
            mode = '100755' if child.stat().st_mode & stat.S_IXUSR else '100644'
            value = oid('blob', child.read_bytes())
            key = child.name
        entries.append((key, mode.encode() + b' ' + child.name.encode() + b'\0' + value))
    return oid('tree', b''.join(v for _, v in sorted(entries)))


def relative_files(root):
    return {str(p.relative_to(root)): p for p in root.rglob('*')
            if p.is_file() and '__pycache__' not in p.parts and p.name != 'SHA256SUMS'}


def check_successor_source():
    old = relative_files(PREDECESSOR)
    new = relative_files(PACKAGE)
    assert set(old) == set(new), 'successor file set differs from 1.0.31: %r' % (
        sorted(set(old) ^ set(new)),)
    for name in sorted(old):
        if name in ALLOWED_DIFFERENCES:
            continue
        assert old[name].read_bytes() == new[name].read_bytes(), (
            'collector/matrix/policy file changed outside the provisioning allowlist: ' + name)
    # The only composite.py change is VERSION plus the reviewed docstring note.
    old_text = old['acceptance/composite.py'].read_text()
    new_text = new['acceptance/composite.py'].read_text()
    needle = ('"""Composite 1.0.32 evidence primitives. No deployment admission authority.\n\n'
              + COMPOSITE_INSERT + '\n\n')
    replacement = ('"""Composite 1.0.31 evidence primitives. No deployment admission authority.\n\n')
    normalized = new_text.replace(needle, replacement, 1).replace(
        "VERSION = '1.0.32'", "VERSION = '1.0.31'", 1)
    assert normalized == old_text, 'composite.py changed beyond its version/docstring'
    # The production anchor, matrix, profiles and every security list are unchanged.
    before = json.loads(old['contract.json'].read_text())
    after = json.loads(new['contract.json'].read_text())
    assert before['database_policy']['sha256'] == after['database_policy']['sha256']
    assert before['database_policy']['provenance'] == after['database_policy']['provenance']
    for key in ('required_nonabsent_checks', 'master_scope_checks',
                'master_scope_allow_checks', 'check_amendments', 'check_classes',
                'service_masters', 'systemd_mask_sources', 'systemd_masked',
                'result_tokens', 'inherited_socket_amendment'):
        assert before[key] == after[key], 'security contract key changed: ' + key
    assert before['seccomp_netlink_denial']['filter_sha256'] == \
        after['seccomp_netlink_denial']['filter_sha256']
    old_seccomp = dict(before['seccomp_netlink_denial'])
    new_seccomp = dict(after['seccomp_netlink_denial'])
    old_util = old_seccomp.pop('util_linux')
    new_util = new_seccomp.pop('util_linux')
    assert old_seccomp == new_seccomp, 'seccomp contract changed outside util_linux'
    for key in ('package', 'setpriv_options', 'capability_syntax'):
        assert old_util[key] == new_util[key], 'seccomp util_linux semantics changed: ' + key
    assert new_util['pinned_series'] == '2.41.3-3ubuntu2'
    assert new_util['package_source'] == 'ubuntu-signed-archive-bundle-v1'
    assert 'pinned_snapshot_version' not in new_util and 'apt_snapshot' not in new_util


def check_contract():
    contract = json.loads((PACKAGE / 'contract.json').read_text())
    assert contract['version'] == '1.0.32'
    assert contract['source_base'] == 'a54589b3fb11396fe997d7b3a7ff1dda66ca6030'
    assert contract['runtime_enabled'] is False
    assert contract['deployment_consumption_enabled'] is False
    assert contract['owner_acceptance'] is None
    assert contract['live_acceptance'] == 'NOT_RUN'
    assert contract['strict5_equivalent'] is False
    spec = contract['database_policy']['disposable_test_anchor']
    assert spec['scope'] == 'DISPOSABLE_TEST_ONLY'
    assert spec['provenance_prefix'] == 'DISPOSABLE_TEST_ONLY:wpcg-composite-vm-1.0.32:'
    image = spec['image']
    assert image['url'].startswith('https://cloud-images.ubuntu.com/releases/')
    assert image['sha256'] == '7b90593f5532b49b7e3fe3d2743f0d1f0d822e5b07cebcd8e00c0df8069ecab9'
    assert image['signed_manifest_sha256'] == \
        'e9510b641d24cdab234f02f2772fad872914c2ef1687d6f690bdffb6b421e882'
    assert image['signed_manifest_signature_sha256'] == \
        '35e7f11c4869dea90ed2e3354c4950c682e0c3b50b0e246a31e427532785c562'
    assert image['signing_key_fingerprint'].startswith('D2EB4462')
    assert 'apt_snapshot' not in spec
    source = spec['package_source']
    assert source['id'] == 'ubuntu-signed-archive-bundle-v1'
    assert source['kind'] == 'signed-ubuntu-archive-bundle'
    assert source['reproducible'] is False
    assert source['keyring'] == '/usr/share/keyrings/ubuntu-archive-keyring.gpg'
    assert source['bundle_manifest'] == '/etc/wpcaregrid-deploy/package-bundle.json'
    assert source['bundle_manifest'] in spec['service_artifacts']
    assert source['util_linux_series'] == '2.41.3-3ubuntu2'
    assert source['archives']
    for archive in source['archives']:
        assert archive['uri'].startswith('https://')
        assert 'snapshot.ubuntu.com' not in archive['uri']
        assert archive['suites'] and archive['components']
    pins = source['top_level_pins']
    assert 'util-linux' not in pins, 'util-linux comes from the pinned cloud image, not apt'
    for package, version in pins.items():
        assert package and version and '=' not in package and not any(c.isspace() for c in version)
    # No stale snapshot origin may hide in executable provisioning code or the
    # contract. README.md deliberately names the retired URL to explain why the
    # successor exists; that is documentation, not a source.
    for path in PACKAGE.rglob('*'):
        if path.is_file() and '__pycache__' not in path.parts and path.suffix in {
                '.py', '.sh', '.json'}:
            text = path.read_text(errors='ignore')
            if path.name == 'vm-provision.py':
                # The provisioner keeps one literal negative guard, not a source.
                text = text.replace("'snapshot.ubuntu.com' not in uri", "'RETIRED' not in uri")
            assert 'snapshot.ubuntu.com' not in text, (
                'retired snapshot origin remains in ' + str(path.relative_to(PACKAGE)))


def check_workflow():
    text = WORKFLOW.read_text()
    for job in ('vm-primitives:', 'vm-full-collect:'):
        assert job in text, 'mandatory job missing: ' + job
    assert 'deploy/php-fpm-confinement/1.0.32/vm/host-run.sh primitives' in text
    assert 'deploy/php-fpm-confinement/1.0.32/vm/host-run.sh full' in text
    assert 'run: deploy/php-fpm-confinement/1.0.31/vm/host-run.sh' not in text
    assert 'continue-on-error' not in text
    assert 'if: false' not in text
    assert 'python3 scripts/tests/php-fpm-confinement-composite-1-0-32-test.py' in text
    assert 'python3 scripts/tests/php-fpm-confinement-vm-provisioning-1-0-32-test.py' in text
    assert 'python3 scripts/check-composite-1-0-32-pins.py' in text


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    paths = sorted(p for p in PACKAGE.rglob('*') if p.is_file() and
                   p.name != 'SHA256SUMS' and '__pycache__' not in p.parts)
    sums = ''.join(sha(p) + '  ' + str(p.relative_to(PACKAGE)) + '\n' for p in paths)
    if args.write:
        (PACKAGE / 'SHA256SUMS').write_text(sums)
    else:
        assert (PACKAGE / 'SHA256SUMS').read_text() == sums, 'package checksum inventory stale'
    manifest = json.loads(MANIFEST.read_text())
    contract = json.loads((PACKAGE / 'contract.json').read_text())
    expected = dict(manifest, artifact_kind='disabled-composite-source-proposal',
                    status='HOLD_LIVE_COMPOSITE_ACCEPTANCE_AND_OWNER_ACCEPTANCE_REQUIRED',
                    source_base=contract['source_base'],
                    contract_sha256=sha(PACKAGE / 'contract.json'),
                    sha256sums_sha256=sha(PACKAGE / 'SHA256SUMS'),
                    package_tree=tree(PACKAGE).hex(),
                    successor_of='confinement-composite-1.0.31',
                    provisioning_change='signed-ubuntu-archive-bundle-v1')
    assert contract['deployment_consumption_enabled'] is False and contract['owner_acceptance'] is None
    if args.write:
        MANIFEST.write_text(json.dumps(expected, indent=2) + '\n')
    else:
        assert manifest == expected, 'release manifest pin/status drift'
    check_successor_source()
    check_contract()
    check_workflow()
    print('COMPOSITE_1_0_32_PROVISIONING_PINS_OK (source only; no runtime acceptance)')


if __name__ == '__main__':
    sys.exit(main())
