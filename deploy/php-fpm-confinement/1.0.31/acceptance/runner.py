#!/usr/bin/env python3
"""Source-only composite bridge. Refuses all live runs and deployment admission.

The --catalog action is offline and enumerates every predecessor file check,
including live:false. --verify is diagnostic and always fails closed while the
mandatory live producers remain incomplete. No acknowledgment/waiver flag exists.
"""
import argparse
import json
from pathlib import Path
import sys
from composite import HERE, checks, exclusive_json, read_json, require, verify_candidate


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--catalog', action='store_true')
    group.add_argument('--run', action='store_true')
    group.add_argument('--verify', type=Path, metavar='EVIDENCE_JSON')
    args = parser.parse_args(argv)
    manifest = read_json(HERE.parent / 'contract.json')
    if args.catalog:
        print(json.dumps({'contract': manifest['contract'], 'runtime_enabled': False,
                          'file_checks': checks(), 'C': 'mandatory; dynamic process, socket, '
                          'network, SCM, FD, service and DB checks are not replaced by this catalog'},
                         indent=2, sort_keys=True))
        return 0
    if args.run:
        require(manifest['runtime_enabled'] is True, 'HOLD: 1.0.31 runtime disabled; source proposal incomplete')
        raise ValueError('HOLD: executable live bridge not complete')
    data = read_json(args.verify)
    verify_candidate(data['plan'], data['rows'], data['cleanup'])
    # Deliberately unreachable: this bridge grants no admission authority.
    raise ValueError('HOLD: deployment consumption is disabled')


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print('COMPOSITE_SECURITY_ACCEPTANCE_HOLD: ' + str(exc), file=sys.stderr)
        sys.exit(1)
