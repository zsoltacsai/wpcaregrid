#!/usr/bin/env python3
"""Real kernel primitive integration, only on an explicitly selected isolated VM.

This never issues a composite/live-service PASS and never loads a profile.
The dedicated VM must already have the exact package profiles loaded.
"""
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from composite import HERE, CONTRACT, VERSION, digest, require, sha, verify_kernel
from hostproof import policy_snapshot
from supervisor import Audit, kernel_proof, namespace_module


@unittest.skipUnless(os.environ.get('WPCG_ISOLATED_VM_TEST')=='1',
                     'requires explicitly selected disposable Linux AppArmor VM')
class KernelIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        require(os.geteuid()==0,'VM tests require root')
        subprocess.run(['systemd-detect-virt','--vm','--quiet'],check=True)
        cls.policy=policy_snapshot()
        cls.tmp=tempfile.TemporaryDirectory(prefix='wpcg-composite-vm-')
        cls.probe=Path(cls.tmp.name)/'probe'
        subprocess.run(['cc','-static','-O2','-Wall','-Wextra','-Werror',str(HERE/'probe.c'),
                        '-o',str(cls.probe)],check=True)
        now=time.time_ns()
        cls.plan={'contract':CONTRACT,'version':VERSION,'run_id':os.urandom(32).hex(),
                  'boot_id':Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                  'source_sha256':'a'*64,'tree_sha256':'b'*64,'profile_sha256':'c'*64,
                  'loaded_profile_sha256':digest(cls.policy),'probe_sha256':sha(cls.probe),
                  'start_ns':now,'end_ns':now+120_000_000_000,'root_master_checks':[],
                  'masked_roots':namespace_module().MASKS}
        cls.plan['plan_sha256']=digest(cls.plan)
        cls.host_mounts=Path('/proc/self/mountinfo').read_bytes()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()
        require(cls.host_mounts==Path('/proc/self/mountinfo').read_bytes(),'host mounts changed')
        require(cls.policy==policy_snapshot(),'policy changed')

    def test_real_supervised_worker_and_root_denials(self):
        for root in (False,True):
            audit=Audit()
            try:
                check={'profile':'wpcaregrid-php-fpm-production','path':'/root/.ssh/id_ed25519',
                       'access':'r','expect':'deny'}
                proof=kernel_proof(self.plan,self.probe,check,root,True,audit,[])
                verify_kernel(proof,check,self.plan,True)
                self.assertTrue(proof['synthetic'])
                audit.finish()
            finally:audit.close()

    def test_real_exact_cli_allow_and_exec_deny(self):
        for access,path,expect in (
            ('r','/var/www/wpcaregrid-production/releases/synthetic/artisan','allow'),
            ('x','/usr/bin/dash','deny')):
            audit=Audit()
            try:
                check={'profile':'wpcaregrid-php-cli-production-build','path':path,'access':access,'expect':expect}
                proof=kernel_proof(self.plan,self.probe,check,False,True,audit,[])
                verify_kernel(proof,check,self.plan,True)
                audit.finish()
            finally:audit.close()


if __name__=='__main__':unittest.main()
