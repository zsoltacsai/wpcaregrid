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
from composite import HERE, binding, canonical, digest, read_json, require, sha, identity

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


def validate_services(raw, matrix):
    masters, workers = set(), set()
    binaries = {'nginx': '/usr/sbin/nginx', 'production': '/usr/sbin/php-fpm8.5'}
    for process in raw['processes']:
        roles = [role for role, profile in matrix['role_profiles'].items()
                 if process['label'] == profile + ' (enforce)' and
                 process['unit'] == matrix['role_units'][role]]
        require(len(roles) == 1, 'COLLECTION_PREREQUISITE: clear transient/unclassified live process before freeze')
        role = roles[0]
        require(process['exe'] == binaries[role], 'wrong live service executable')
        require(process['cgroup'] == '0::/system.slice/' + matrix['role_units'][role],
                'wrong live service cgroup')
        if process['uids'] == [0] * 4 and process['gids'] == [0] * 4:
            masters.add(role)
        else:
            require(process['uids'] == [33] * 4 and process['gids'] == [33] * 4,
                    'wrong live worker credentials')
            workers.add(role)
    require(masters == set(binaries) and workers == set(binaries),
            'missing exact confined root master or worker')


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
