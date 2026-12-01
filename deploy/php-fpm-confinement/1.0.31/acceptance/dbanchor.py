"""Database identity trust anchors for the composite collector. No admission authority.

Two scopes exist. Neither is selected by caller configuration (collect() still
requires config == {}), and the collector never writes or derives a policy:

PRODUCTION
    contract.database_policy.sha256/provenance pinned in reviewed source from a
    separately reviewed host policy receipt. Both are null today, so production
    collection HOLDs. Once either is set, this scope is the only one consulted,
    and anything carrying the DISPOSABLE_TEST_ONLY mark is rejected.

DISPOSABLE_TEST_ONLY
    Consulted only while the production anchor is null and the running machine
    proves it is the disposable QEMU/KVM review VM: KVM virtualization plus the
    fixed DMI chassis asset tag and a per-run DMI serial nonce that the host
    launcher passes to QEMU. The policy is written by the VM provisioner (root)
    and is bound to the pinned cloud image checksum, the pinned apt snapshot, the
    provisioner's own source hash and the re-hashed test service artifacts. Its
    provenance is prefix + digest(binding); the UUIDs are fixed in source. This
    is a test authority for the disposable VM only and is never a production
    receipt. A hypervisor that deliberately forges the DMI identity is outside
    this bound; such a host also lacks the source-pinned test artifacts.
"""
import json
from pathlib import Path
import re
import stat
import subprocess
from composite import digest, read_json, require, sha

SCOPE_PRODUCTION = 'PRODUCTION'
SCOPE_DISPOSABLE = 'DISPOSABLE_TEST_ONLY'
MISSING = 'COLLECTION_PREREQUISITE: independently reviewed DB policy hash/provenance missing'
UUID = re.compile(r'[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}')
HEX = re.compile(r'[0-9a-f]{64}')
BINDING_KEYS = {'scope', 'image_url', 'image_sha256', 'apt_snapshot', 'provisioner_sha256',
                'dmi_product_serial', 'service_artifacts'}


def trusted_chain(path):
    """Root-owned, not group/other writable, no symlink anywhere; leaf is one regular file."""
    path = Path(path)
    require(path.is_absolute() and '..' not in path.parts, 'DB policy path must be absolute')
    for component in [path, *path.parents]:
        st = component.lstat()
        require(st.st_uid == 0 and not st.st_mode & 0o022 and not stat.S_ISLNK(st.st_mode),
                'DB policy trust path is writable or symlinked')
    leaf = path.lstat()
    require(stat.S_ISREG(leaf.st_mode) and leaf.st_nlink == 1, 'DB policy is not one regular file')


def identities(database):
    require(isinstance(database, dict) and set(database) == {'production', 'restore'}, 'DB policy instances')
    for value in database.values():
        require(isinstance(value, dict) and set(value) == {'uuid', 'executable_sha256'} and
                isinstance(value['uuid'], str) and UUID.fullmatch(value['uuid']) is not None and
                isinstance(value['executable_sha256'], str) and
                HEX.fullmatch(value['executable_sha256']) is not None, 'DB policy identity')
    return database


def marked(value):
    return SCOPE_DISPOSABLE in json.dumps(value, sort_keys=True)


def production(anchor):
    require(isinstance(anchor.get('sha256'), str) and HEX.fullmatch(anchor['sha256']) is not None and
            isinstance(anchor.get('provenance'), str) and anchor['provenance'].strip() != '', MISSING)
    require(not marked(anchor['provenance']), 'disposable test provenance cannot be a production anchor')
    path = Path(anchor['path'])
    trusted_chain(path)
    require(sha(path) == anchor['sha256'], 'DB policy trusted hash mismatch')
    policy = read_json(path)
    require(not marked(policy), 'disposable test DB policy rejected in production scope')
    require(set(policy) == {'database', 'provenance'} and
            policy['provenance'] == anchor['provenance'], 'DB policy provenance mismatch')
    identities(policy['database'])
    return policy['database'], {'scope': SCOPE_PRODUCTION, 'path': str(path),
                                'sha256': anchor['sha256'], 'provenance': anchor['provenance']}


def detect_virtualization():
    proc = subprocess.run(['/usr/bin/systemd-detect-virt', '--vm'], capture_output=True, text=True, timeout=10)
    return proc.stdout.strip()


def environment(spec, dmi=Path('/sys/class/dmi/id'), virtualization=detect_virtualization):
    """Positive proof of the disposable review VM. Absence of any marker fails."""
    actual = virtualization()
    require(actual == spec['virtualization'], 'not the disposable KVM review VM: ' + repr(actual))
    asset = (Path(dmi) / 'chassis_asset_tag').read_text().strip()
    serial = (Path(dmi) / 'product_serial').read_text().strip()
    require(asset == spec['dmi_chassis_asset_tag'], 'disposable VM DMI asset tag missing')
    require(re.fullmatch(re.escape(spec['dmi_product_serial_prefix']) + '[0-9a-f]{32}', serial) is not None,
            'disposable VM DMI serial nonce missing')
    return {'virtualization': actual, 'chassis_asset_tag': asset, 'product_serial': serial}


def disposable_spec(anchor):
    spec = anchor.get('disposable_test_anchor')
    require(isinstance(spec, dict) and spec.get('scope') == SCOPE_DISPOSABLE and
            isinstance(spec.get('provenance_prefix'), str) and
            spec['provenance_prefix'].startswith(SCOPE_DISPOSABLE + ':'), MISSING)
    return spec


def binding_document(spec, host, provisioner_sha256, env, artifact_hash=sha):
    """Built only by the VM provisioner after the services exist."""
    require(host.get('image_sha256') == spec['image']['sha256'] and
            host.get('image_url') == spec['image']['url'], 'host image attestation differs from source pin')
    binding = {'scope': SCOPE_DISPOSABLE, 'image_url': host['image_url'], 'image_sha256': host['image_sha256'],
               'apt_snapshot': spec['apt_snapshot'], 'provisioner_sha256': provisioner_sha256,
               'dmi_product_serial': env['product_serial'],
               'service_artifacts': {path: artifact_hash(path) for path in spec['service_artifacts']}}
    mysqld = binding['service_artifacts'][spec['mysqld']]
    database = {name: {'uuid': spec['database'][name]['uuid'], 'executable_sha256': mysqld}
                for name in ('production', 'restore')}
    return {'database': database, 'provenance': spec['provenance_prefix'] + digest(binding),
            'disposable_binding': binding}


def disposable(spec, path, provisioner_sha256, env, artifact_hash=sha):
    path = Path(path)
    trusted_chain(path)
    policy = read_json(path)
    require(set(policy) == {'database', 'provenance', 'disposable_binding'}, 'disposable DB policy schema')
    binding = policy['disposable_binding']
    require(isinstance(binding, dict) and set(binding) == BINDING_KEYS and
            binding['scope'] == SCOPE_DISPOSABLE, 'disposable binding schema')
    require(binding['image_url'] == spec['image']['url'] and
            binding['image_sha256'] == spec['image']['sha256'], 'disposable image differs from source pin')
    require(binding['apt_snapshot'] == spec['apt_snapshot'], 'disposable apt snapshot differs')
    require(binding['provisioner_sha256'] == provisioner_sha256, 'disposable provisioner hash differs')
    require(binding['dmi_product_serial'] == env['product_serial'], 'disposable policy from another VM run')
    artifacts = binding['service_artifacts']
    require(isinstance(artifacts, dict) and sorted(artifacts) == sorted(spec['service_artifacts']),
            'disposable service artifact set differs')
    for name, pinned in artifacts.items():
        require(isinstance(pinned, str) and HEX.fullmatch(pinned) is not None and artifact_hash(name) == pinned,
                'disposable service artifact changed: ' + name)
    require(policy['provenance'] == spec['provenance_prefix'] + digest(binding), 'disposable provenance not bound')
    identities(policy['database'])
    for name in ('production', 'restore'):
        require(policy['database'][name]['uuid'] == spec['database'][name]['uuid'],
                'disposable DB UUID differs from source')
        require(policy['database'][name]['executable_sha256'] == artifacts[spec['mysqld']],
                'disposable DB executable differs from bound artifact')
    return policy['database'], {'scope': SCOPE_DISPOSABLE, 'path': str(path), 'sha256': sha(path),
                                'provenance': policy['provenance'], 'binding_sha256': digest(binding),
                                'environment': env}


def resolve(contract, provisioner_sha256, environment_probe=environment, artifact_hash=sha):
    anchor = contract['database_policy']
    if anchor.get('sha256') is not None or anchor.get('provenance') is not None:
        # A production anchor exists: the disposable scope is never consulted.
        return production(anchor)
    spec = disposable_spec(anchor)
    try:
        env = environment_probe(spec)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise ValueError(MISSING + ' (production anchor null; disposable test scope not proven: ' +
                         str(exc) + ')') from None
    return disposable(spec, anchor['path'], provisioner_sha256, env, artifact_hash)
