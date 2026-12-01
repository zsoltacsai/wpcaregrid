#!/usr/bin/env python3
"""Pinned live-inventory bridge; database/syscall integration remains HOLD.

Uses the predecessor's complete process/cgroup/FD collector and strict inventory
validator without invoking its production_surface file-content scanner, relaxed
verdicts, owner acknowledgments, fixture preparation or deployment runner.
"""
import importlib.util
import json
from pathlib import Path
import sys
from composite import HERE, binding, canonical, digest, read_json, require, sha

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
        require(len(roles) == 1, 'unknown/ambiguous live process class')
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
    return result


def main():
    manifest = read_json(HERE.parent / 'contract.json')
    require(manifest['runtime_enabled'] is True, '1.0.31 live bridge disabled pending completed review')
    raise ValueError('HOLD: live syscall and real DB UUID bridge not complete')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
