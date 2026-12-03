#!/usr/bin/env python3
"""Composite source collector with deployment admission disabled.

The --catalog action is offline and retains every predecessor file check.
--collect owns a complete supervised collection; --verify is diagnostic only and
accepts either successful evidence.json or the pre-verification verifier-input.json
that a failed collection retains for exact offline reproduction.
No acknowledgment/waiver flag or deployment consumption authority exists.
"""
import argparse
import json
from pathlib import Path
import sys
import subprocess
from composite import HERE, checks, exclusive_json, read_json, require, verify_candidate


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--catalog', action='store_true')
    group.add_argument('--run', action='store_true')
    group.add_argument('--verify', type=Path, metavar='EVIDENCE_JSON')
    group.add_argument('--collect', nargs=2, type=Path, metavar=('CONFIG','NEW_OUTPUT_DIRECTORY'))
    parser.add_argument('--credentials-fd', type=int)
    args = parser.parse_args(argv)
    manifest = read_json(HERE.parent / 'contract.json')
    if args.catalog:
        print(json.dumps({'contract': manifest['contract'], 'runtime_enabled': False,
                          'file_checks': checks(), 'C': 'mandatory; dynamic process, socket, '
                          'network, SCM, FD, service and DB checks are not replaced by this catalog'},
                         indent=2, sort_keys=True))
        return 0
    if args.collect:
        require(args.credentials_fd is not None, 'DB credential descriptor required')
        from execution import collect
        print(collect(*args.collect, args.credentials_fd))
        return 0
    if args.run:
        raise ValueError('runtime disabled for bare --run; supervised --collect requires explicit inputs')
    data = read_json(args.verify)
    verify_candidate(data['plan'], data['rows'], data['cleanup'], data.get('live'))
    print('COMPOSITE_EVIDENCE_VALIDATED_UNTRUSTED: offline verification grants no PASS or deployment authority')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as exc:
        code = 'COMPOSITE_COLLECTION_FAILED' if '--collect' in sys.argv else 'COMPOSITE_SECURITY_ACCEPTANCE_HOLD'
        print(code + ': ' + str(exc), file=sys.stderr)
        sys.exit(1)
