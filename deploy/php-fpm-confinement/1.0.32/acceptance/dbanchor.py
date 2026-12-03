"""Database identity trust anchors for the composite collector. No admission authority.

Two mutually exclusive scopes exist. Neither is selected by caller configuration
(collect() still requires config == {}), and the collector never writes or
derives a policy. The scope is selected by the observed machine, never by the
contract's production anchor being set or unset:

PRODUCTION
    contract.database_policy.sha256/provenance pinned in reviewed source from a
    separately reviewed root-console host policy receipt. This is the only scope
    consulted on a machine that is not the positively proven disposable review
    VM, and anything carrying the DISPOSABLE_TEST_ONLY mark is rejected.
    Collection still HOLDs unless the exact file and bytes are present on this
    host; the pin is a trust root, not an acceptance, consumption or
    Owner-approval flag.

    The exact production systemd unit and cgroup are source-pinned below to the
    measured reviewed host path: the vendor ``mysql@.service`` sets
    ``Slice=system-mysql.slice``, so the running instance lives under
    ``0::/system.slice/system-mysql.slice/mysql@<instance>.service``. The host
    policy must carry that exact path; no suffix match and no alternate slice
    is accepted.

DISPOSABLE_TEST_ONLY
    Selected only on a machine that positively proves it is the disposable
    QEMU/KVM review VM: KVM virtualization plus the fixed DMI chassis asset tag
    and a per-run DMI serial nonce that the host launcher passes to QEMU. Pinning
    the production anchor does not disable this scope: the pin is the production
    trust root, not a switch, and the disposable acceptance harness stays a peer
    of the production path rather than a fallback for a null anchor. Every
    non-VM machine selects PRODUCTION above, so a production host never consults
    this scope, and the VM never consults the production receipt. The policy is
    written by the VM provisioner (root), which never overwrites an existing
    policy receipt, and is bound to the pinned cloud image URL/SHA and signed
    manifest pins, the pinned signed-archive package source (with its resolved
    bundle manifest in the service artifact set), the provisioner's own source
    hash and the re-hashed test service artifacts. Its provenance is prefix +
    digest(binding); the UUIDs, units and cgroups are fixed in source (the VM
    unit replaces the vendor unit with ``Slice=system.slice``). This is a test
    authority for the disposable VM only and is never a production receipt. A
    hypervisor that deliberately forges the DMI identity is outside this bound;
    such a host also lacks the source-pinned test artifacts.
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
UNIT = re.compile(r'mysql@wpcaregrid-production(?:-restore)?\.service')
CGROUP = re.compile(r'0::/system\.slice/(?:[A-Za-z0-9@_.-]+/)*'
                    r'(mysql@wpcaregrid-production(?:-restore)?\.service)')
BINDING_KEYS = {'scope', 'image_url', 'image_sha256', 'image_manifest_sha256',
                'image_manifest_signature_sha256', 'package_source', 'package_source_sha256',
                'provisioner_sha256', 'dmi_product_serial', 'service_artifacts'}
IDENTITY_KEYS = {'uuid', 'executable_sha256', 'unit', 'cgroup'}

# Exact per-instance production service binding. The running unit name and the
# measured vendor slice are fixed here, not supplied by a policy or a caller.
PRODUCTION_UNITS = {'production': 'mysql@wpcaregrid-production.service',
                    'restore': 'mysql@wpcaregrid-production-restore.service'}
PRODUCTION_CGROUP_PREFIX = '0::/system.slice/system-mysql.slice/'
PRODUCTION_BINDINGS = {name: {'unit': unit, 'cgroup': PRODUCTION_CGROUP_PREFIX + unit}
                       for name, unit in PRODUCTION_UNITS.items()}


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


def identities(database, expected=None):
    """Validate both instance identities, including the exact unit/cgroup binding.

    ``expected`` is a source-owned per-instance ``{unit, cgroup}`` map. When given,
    both fields must match it exactly; this is how PRODUCTION and
    DISPOSABLE_TEST_ONLY stay separate. No suffix, prefix or alternate-slice
    comparison exists.
    """
    require(isinstance(database, dict) and set(database) == {'production', 'restore'}, 'DB policy instances')
    require(expected is None or (isinstance(expected, dict) and set(expected) == {'production', 'restore'}),
            'DB policy expected binding')
    for name, value in database.items():
        require(isinstance(value, dict) and set(value) == IDENTITY_KEYS, 'DB policy identity')
        require(isinstance(value['uuid'], str) and UUID.fullmatch(value['uuid']) is not None, 'DB policy identity')
        require(isinstance(value['executable_sha256'], str) and
                HEX.fullmatch(value['executable_sha256']) is not None, 'DB policy identity')
        require(isinstance(value['unit'], str) and UNIT.fullmatch(value['unit']) is not None and
                value['unit'] == PRODUCTION_UNITS[name], 'DB policy unit')
        require(isinstance(value['cgroup'], str) and CGROUP.fullmatch(value['cgroup']) is not None,
                'DB policy cgroup')
        match = CGROUP.fullmatch(value['cgroup'])
        require(match is not None and match.group(1) == value['unit'],
                'DB policy cgroup/unit mismatch')
        if expected is not None:
            binding = expected[name]
            require(isinstance(binding, dict) and set(binding) == {'unit', 'cgroup'},
                    'DB policy expected binding')
            require(isinstance(binding['unit'], str) and isinstance(binding['cgroup'], str) and
                    value['unit'] == binding['unit'] and value['cgroup'] == binding['cgroup'],
                    'DB policy service binding differs from source pin')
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
    identities(policy['database'], PRODUCTION_BINDINGS)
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


def disposable_bindings(spec):
    """The source-pinned per-instance service binding of the disposable VM."""
    bindings = {name: {'unit': spec['database'][name].get('unit'),
                       'cgroup': spec['database'][name].get('cgroup')}
                for name in ('production', 'restore')}
    identities({name: {**bindings[name], 'uuid': spec['database'][name].get('uuid'),
                       'executable_sha256': '0' * 64} for name in ('production', 'restore')})
    return bindings


def binding_document(spec, host, provisioner_sha256, env, artifact_hash=sha):
    """Built only by the VM provisioner after the services exist."""
    require(host.get('image_sha256') == spec['image']['sha256'] and
            host.get('image_url') == spec['image']['url'], 'host image attestation differs from source pin')
    require(host.get('image_manifest_sha256') == spec['image']['signed_manifest_sha256'] and
            host.get('image_manifest_signature_sha256') ==
            spec['image']['signed_manifest_signature_sha256'],
            'host image manifest attestation differs from source pin')
    source = spec['package_source']
    require(isinstance(source, dict) and source.get('id') == 'ubuntu-signed-archive-bundle-v1',
            'disposable package source definition missing')
    binding = {'scope': SCOPE_DISPOSABLE, 'image_url': host['image_url'],
               'image_sha256': host['image_sha256'],
               'image_manifest_sha256': host['image_manifest_sha256'],
               'image_manifest_signature_sha256': host['image_manifest_signature_sha256'],
               'package_source': source['id'], 'package_source_sha256': digest(source),
               'provisioner_sha256': provisioner_sha256,
               'dmi_product_serial': env['product_serial'],
               'service_artifacts': {path: artifact_hash(path) for path in spec['service_artifacts']}}
    mysqld = binding['service_artifacts'][spec['mysqld']]
    bindings = disposable_bindings(spec)
    database = {name: {'uuid': spec['database'][name]['uuid'], 'executable_sha256': mysqld,
                       'unit': bindings[name]['unit'], 'cgroup': bindings[name]['cgroup']}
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
    require(binding['image_manifest_sha256'] == spec['image']['signed_manifest_sha256'] and
            binding['image_manifest_signature_sha256'] ==
            spec['image']['signed_manifest_signature_sha256'],
            'disposable image manifest differs from source pin')
    source = spec['package_source']
    require(isinstance(source, dict) and binding['package_source'] == source.get('id'),
            'disposable package source differs')
    require(binding['package_source_sha256'] == digest(source),
            'disposable package source definition differs')
    require(binding['provisioner_sha256'] == provisioner_sha256, 'disposable provisioner hash differs')
    require(binding['dmi_product_serial'] == env['product_serial'], 'disposable policy from another VM run')
    artifacts = binding['service_artifacts']
    require(isinstance(artifacts, dict) and sorted(artifacts) == sorted(spec['service_artifacts']),
            'disposable service artifact set differs')
    for name, pinned in artifacts.items():
        require(isinstance(pinned, str) and HEX.fullmatch(pinned) is not None and artifact_hash(name) == pinned,
                'disposable service artifact changed: ' + name)
    require(policy['provenance'] == spec['provenance_prefix'] + digest(binding), 'disposable provenance not bound')
    bindings = disposable_bindings(spec)
    identities(policy['database'], bindings)
    for name in ('production', 'restore'):
        require(policy['database'][name]['uuid'] == spec['database'][name]['uuid'],
                'disposable DB UUID differs from source')
        require(policy['database'][name]['executable_sha256'] == artifacts[spec['mysqld']],
                'disposable DB executable differs from bound artifact')
    return policy['database'], {'scope': SCOPE_DISPOSABLE, 'path': str(path), 'sha256': sha(path),
                                'provenance': policy['provenance'], 'binding_sha256': digest(binding),
                                'environment': env}


def resolve(contract, provisioner_sha256, environment_probe=environment, artifact_hash=sha):
    """Select exactly one scope from the observed machine, never from caller input.

    A machine that positively proves it is the disposable review VM resolves the
    DISPOSABLE_TEST_ONLY policy only, whether or not the contract pins a
    production anchor. Every other machine resolves the pinned PRODUCTION anchor
    only. A failed environment proof is the expected outcome on a production
    host, so it falls through to PRODUCTION instead of being reported as a
    missing anchor; a malformed ``disposable_test_anchor`` definition is still a
    hard contract error.
    """
    anchor = contract['database_policy']
    require(isinstance(anchor, dict), MISSING)
    if 'disposable_test_anchor' in anchor:
        spec = disposable_spec(anchor)
        try:
            env = environment_probe(spec)
        except (OSError, ValueError, subprocess.SubprocessError):
            env = None
        if env is not None:
            return disposable(spec, anchor['path'], provisioner_sha256, env, artifact_hash)
    return production(anchor)
