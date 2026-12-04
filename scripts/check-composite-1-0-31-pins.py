#!/usr/bin/env python3
"""Check or regenerate the disabled composite proposal's complete pin chain."""
import argparse
import hashlib
import json
from pathlib import Path
import stat

ROOT=Path(__file__).resolve().parents[1]
PACKAGE=ROOT/'deploy/php-fpm-confinement/1.0.31'
MANIFEST=ROOT/'deploy/release-manifests/confinement-composite-1.0.31.json'

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def oid(kind,data):
    return hashlib.sha1(kind.encode()+b' '+str(len(data)).encode()+b'\0'+data).digest()

def tree(path):
    entries=[]
    for child in path.iterdir():
        if child.name=='__pycache__':continue
        assert not child.is_symlink(), 'unexpected source symlink'
        if child.is_dir():mode='40000';value=tree(child);key=child.name+'/'
        else:
            mode='100755' if child.stat().st_mode & stat.S_IXUSR else '100644'
            value=oid('blob',child.read_bytes());key=child.name
        entries.append((key,mode.encode()+b' '+child.name.encode()+b'\0'+value))
    return oid('tree',b''.join(v for _,v in sorted(entries)))

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--write',action='store_true');args=parser.parse_args()
    paths=sorted(p for p in PACKAGE.rglob('*') if p.is_file() and
                 p.name!='SHA256SUMS' and '__pycache__' not in p.parts)
    sums=''.join(sha(p)+'  '+str(p.relative_to(PACKAGE))+'\n' for p in paths)
    if args.write:(PACKAGE/'SHA256SUMS').write_text(sums)
    else:assert (PACKAGE/'SHA256SUMS').read_text()==sums, 'package checksum inventory stale'
    manifest=json.loads(MANIFEST.read_text())
    contract=json.loads((PACKAGE/'contract.json').read_text())
    expected=dict(manifest,artifact_kind='disabled-composite-source-proposal',
                  status='HOLD_LIVE_COMPOSITE_ACCEPTANCE_AND_OWNER_ACCEPTANCE_REQUIRED',
                  source_base=contract['source_base'],contract_sha256=sha(PACKAGE/'contract.json'),
                  sha256sums_sha256=sha(PACKAGE/'SHA256SUMS'),package_tree=tree(PACKAGE).hex())
    assert contract['deployment_consumption_enabled'] is False and contract['owner_acceptance'] is None
    if args.write:MANIFEST.write_text(json.dumps(expected,indent=2)+'\n')
    else:assert manifest==expected, 'release manifest pin/status drift'
    print('COMPOSITE_SOURCE_PINS_OK (no runtime acceptance)')

if __name__=='__main__':main()
