#!/usr/bin/env python3
"""Pinned live-inventory bridge used by the supervised C transaction.

Uses the predecessor's complete process/cgroup/FD collector and strict inventory
validator without invoking its production_surface file-content scanner, relaxed
verdicts, owner acknowledgments, fixture preparation or deployment runner.
The full live syscall/DB producer is live-runtime.py; execution.py owns its lifetime.
"""
import importlib.util
import json
from pathlib import Path
import sys
from composite import HERE, binding, canonical, digest, enforce_label, read_json, require, sha, identity

PREVIOUS = HERE.parent.parent / '1.0.30' / 'acceptance'


def load_pinned(filename, module_name):
    pins = read_json(HERE.parent / 'LINEAGE.json')['external_files']
    path = PREVIOUS / filename
    require(sha(path) == pins[filename], 'live bridge dependency pin mismatch')
    spec = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def collect_inventory(plan, proc='/proc', cgroup='/sys/fs/cgroup'):
    collector = load_pinned('collect-peers.py', 'composite_legacy_collector')
    matrix = read_json(HERE / 'legacy-matrix.json')
    # No production_surface(): that scanner reads files matching the old canary
    # length. Composite inventory has no reason to inspect host leaf contents.
    raw = collector.collect({unit: unit for unit in matrix['inventory_units']},
                            proc=proc, cgroup=cgroup, uid=33,
                            matrix_sha256=sha(HERE / 'legacy-matrix.json'),
                            attempts=1, pause=0, production=None)
    return {'binding': binding(plan), 'raw': raw, 'raw_sha256': digest(raw)}


def reviewed_masters():
    return read_json(HERE.parent / 'contract.json')['service_masters']


def service_roles(raw, matrix):
    """Exactly one observed master per role (its parent is outside the role); every
    other role process is a direct child of that master. No uid is assumed here."""
    result = {}
    for role, unit in matrix['role_units'].items():
        profile = matrix['role_profiles'][role]
        procs = [p for p in raw['processes'] if p['unit'] == unit and enforce_label(p['label'], profile)]
        pids = {p['pid'] for p in procs}
        masters = [p for p in procs if p['ppid'] not in pids]
        require(len(masters) == 1, 'missing exact confined master or worker: ' + role)
        workers = [p for p in procs if p['ppid'] == masters[0]['pid']]
        require(workers and len(workers) + 1 == len(procs),
                'missing exact confined master or worker: ' + role)
        result[role] = {'master': masters[0], 'workers': workers}
    return result


def validate_services(raw, matrix):
    """Attachment of every process, then the reviewed master identity per role.

    The reviewed 1.0.30 production unit runs its FPM master as www-data (uid/gid 33,
    empty capability bounding set); nginx.service keeps a root master. The expected
    identities are pinned in contract.service_masters, never supplied by a caller.
    """
    binaries = {'nginx': '/usr/sbin/nginx', 'production': '/usr/sbin/php-fpm8.5'}
    for process in raw['processes']:
        roles = [role for role, profile in matrix['role_profiles'].items()
                 if enforce_label(process['label'], profile) and
                 process['unit'] == matrix['role_units'][role]]
        require(len(roles) == 1, 'COLLECTION_PREREQUISITE: clear transient/unclassified live process before freeze')
        role = roles[0]
        require(process['exe'] == binaries[role], 'wrong live service executable')
        require(process['cgroup'] == '0::/system.slice/' + matrix['role_units'][role],
                'wrong live service cgroup')
    expected = reviewed_masters()
    roles = service_roles(raw, matrix)
    require(set(roles) == set(binaries) == set(expected), 'missing exact confined master or worker')
    for role, found in roles.items():
        master, spec = found['master'], expected[role]
        require(master['uids'] == spec['uids'] and master['gids'] == spec['gids'] and
                master['exe'] == spec['exe'] and master['unit'] == spec['unit'],
                'observed master differs from reviewed unit: ' + role)
        for worker in found['workers']:
            require(worker['uids'] == [33] * 4 and worker['gids'] == [33] * 4, 'wrong live worker credentials')
    return roles


def attest_service_masters(document, plan):
    """Live /proc attestation of each observed master; zero capabilities where reviewed."""
    from composite import zero_caps
    require(document['binding'] == binding(plan), 'master attestation binding replay')
    matrix = read_json(HERE / 'legacy-matrix.json')
    roles = service_roles(document['raw'], matrix)
    expected = reviewed_masters()
    result = {}
    for role, found in roles.items():
        observed = identity(found['master']['pid'])
        spec = expected[role]
        require(observed['start_ticks'] == found['master']['starttime'] and
                enforce_label(observed['label'], spec['profile']) and observed['exe'] == spec['exe'] and
                observed['uids'] == spec['uids'] and observed['gids'] == spec['gids'] and
                observed['cgroup'].strip() == '0::/system.slice/' + spec['unit'],
                'observed master identity differs: ' + role)
        if spec['zero_capabilities']:
            require(observed['uids'] != [0] * 4 and zero_caps(observed),
                    'reviewed unprivileged master is root or holds capabilities: ' + role)
        if spec.get('empty_bounding_set'):
            require(int(observed['caps']['CapBnd'], 16) == 0, 'master bounding set not empty: ' + role)
        if spec.get('capability_policy'):
            require(observed['caps'] == spec['capability_policy'],
                    'master capability policy differs: ' + role)
        if spec.get('no_new_privs'):
            require(observed.get('no_new_privs') == 1, 'master lacks NoNewPrivs: ' + role)
        result[role] = observed
    return {'binding': binding(plan), 'masters': result}


def verify_service_masters(attestation, document, plan):
    from composite import zero_caps
    require(attestation['binding'] == binding(plan), 'master attestation replay')
    roles = service_roles(document['raw'], read_json(HERE / 'legacy-matrix.json'))
    expected = reviewed_masters()
    require(set(attestation['masters']) == set(roles) == set(expected), 'master attestation omission')
    for role, observed in attestation['masters'].items():
        spec = expected[role]
        require(observed['pid'] == roles[role]['master']['pid'] and observed['uids'] == spec['uids'] and
                observed['gids'] == spec['gids'] and enforce_label(observed['label'], spec['profile']),
                'master attestation substitution')
        if spec['zero_capabilities']:
            require(observed['uids'] != [0] * 4 and zero_caps(observed), 'master capability attestation')
        if spec.get('empty_bounding_set'):
            require(int(observed['caps']['CapBnd'], 16) == 0, 'master capability attestation')
        if spec.get('capability_policy'):
            require(observed['caps'] == spec['capability_policy'], 'master capability attestation')
        if spec.get('no_new_privs'):
            require(observed.get('no_new_privs') == 1, 'master capability attestation')


def attest_original_services(document, plan):
    require(document['binding']==binding(plan), 'original executable binding replay')
    result={}
    for process in document['raw']['processes']:
        pid=process['pid']
        before=identity(pid)
        require(before['start_ticks']==process['starttime'] and before['exe']==process['exe'] and
                before['label']==process['label'], 'original executable process changed')
        actual=sha(Path('/proc')/str(pid)/'exe')
        require(actual==sha(process['exe']), 'service executable differs from original disk bytes')
        require(before==identity(pid), 'original executable identity churn')
        result[str(pid)]={'identity':before,'executable_sha256':actual}
    require(result,'no original service executable witnesses')
    return {'binding':binding(plan),'processes':result,'synthetic':False}


def verify_inventory(document, plan, phase='before'):
    legacy = load_pinned('verify-acceptance.py', 'composite_inventory_preflight')
    matrix = read_json(HERE / 'legacy-matrix.json')
    require(document['binding'] == binding(plan), 'inventory binding replay')
    raw=document['raw']
    require(document['raw_sha256']==digest(raw), 'inventory digest mismatch')
    validate_services(raw,matrix)
    verdict=legacy.Verdict()
    result=legacy.check_inventory(verdict,matrix,raw,phase,list(matrix['role_profiles']),
                                  'post',sha(HERE/'legacy-matrix.json'),plan['boot_id'].replace('-',''))
    require(not verdict.failures and not verdict.unproven,
            'live inventory preflight rejected: '+str(verdict.failures))
    return result


def verify_inventory_pair(before, after, plan):
    legacy = load_pinned('verify-acceptance.py', 'composite_legacy_inventory_verifier')
    matrix = read_json(HERE / 'legacy-matrix.json')
    verdict = legacy.Verdict()
    ids = []
    for phase, document in (('before', before), ('after', after)):
        require(document['binding'] == binding(plan), 'inventory binding replay')
        raw = document['raw']
        require(document['raw_sha256'] == digest(raw), 'inventory digest mismatch')
        require(plan['start_ns'] <= raw['collected_start_ns'] <= raw['collected_end_ns'] <= plan['end_ns'],
                'inventory outside run')
        validate_services(raw, matrix)
        ids.append(legacy.check_inventory(verdict, matrix, raw, phase,
                   list(matrix['role_profiles']), 'post', sha(HERE / 'legacy-matrix.json'),
                   plan['boot_id'].replace('-', '')))
    require(not verdict.failures and not verdict.unproven, 'live inventory rejected: ' + str(verdict.failures))
    require(legacy.identity(before['raw']) == legacy.identity(after['raw']), 'live process churn/reuse')
    require(before['raw']['collected_end_ns'] <= after['raw']['collected_start_ns'], 'inventory order')
    # Require exact FD target inventory stability as well as allowed targets.
    for pid in ids[0]:
        require(pid in ids[1] and ids[0][pid]['fds'] == ids[1][pid]['fds'], 'live FD inventory changed')
    return ids


def dynamic_catalog(inventory):
    legacy = load_pinned('verify-acceptance.py', 'composite_legacy_catalog')
    matrix = read_json(HERE / 'legacy-matrix.json')
    peers = {role: sorted(p['pid'] for p in inventory['processes']
                          if p['unit'] == unit and p['uids'] == [33] * 4)
             for role, unit in matrix['role_units'].items()}
    result = {}
    for profile in matrix['profiles']:
        expected, _ = legacy.expected_checks(matrix, profile, peers, 'post')
        result[profile] = {key: {'kind': kind, 'spec': spec} for key, (kind, spec) in expected.items()}
    result['wpcaregrid-php-fpm-production']['socket:static-mysql-vendor'] = {
        'kind':'socket', 'spec':{'path':'/run/mysqld/mysqld.sock','access':'rw',
                                'expect':'deny','optional':False}}
    return result


def main():
    raise ValueError('use runner.py --collect for the complete supervised C transaction')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
