#!/usr/bin/env python3
"""Real kernel integration, only inside the provable disposable review VM.

vm/host-run.sh boots the pinned image and acceptance/vm-provision.py loads the exact
pinned profiles and test services first; this module never loads a profile. The
primitive tests issue no PASS. The complete A/B/C test calls the real owned
execution.collect transaction; with the DISPOSABLE_TEST_ONLY DB anchor its result is
test evidence only (database_anchor_scope records that), never production or Owner
acceptance. A missing VM proof, fixture, anchor or kernel feature is a failure.
"""
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from composite import HERE, CONTRACT, VERSION, digest, require, sha, verify_kernel
from hostproof import policy_snapshot
from supervisor import Audit, kernel_proof, namespace_module


class KernelIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        require(os.environ.get('WPCG_ISOLATED_VM_TEST')=='1', 'VM tests require explicit disposable VM selection')
        require(os.geteuid()==0,'VM tests require root')
        subprocess.run(['systemd-detect-virt','--vm','--quiet'],check=True)
        import dbanchor
        spec=__import__('composite').reviewed_contract()['database_policy']['disposable_test_anchor']
        cls.vm=dbanchor.environment(spec)  # KVM + DMI asset tag + per-run serial nonce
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
                  'seccomp_filter_sha256':__import__('seccomp').rule()['filter_sha256'],
                  'start_ns':now,'end_ns':now+120_000_000_000,
                  'master_scope_checks':__import__('composite').reviewed_contract()['master_scope_checks'],
                  'master_scope_allow_checks':__import__('composite').reviewed_contract()['master_scope_allow_checks'],
                  'masked_roots':namespace_module().MASKS}
        cls.plan['plan_sha256']=digest(cls.plan)
        cls.host_mounts=Path('/proc/self/mountinfo').read_bytes()

    def setUp(self):
        self.plan = dict(type(self).plan, run_id=os.urandom(32).hex(),
                         start_ns=time.time_ns(), end_ns=time.time_ns()+960_000_000_000)
        self.plan['plan_sha256']=digest({k:v for k,v in self.plan.items() if k!='plan_sha256'})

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
            ('x','/usr/bin/dash','deny'),
            ('x','/usr/bin/python3','deny'),
            ('w','/var/www/wpcaregrid-production/releases/synthetic/artisan','deny')):
            audit=Audit()
            try:
                check={'profile':'wpcaregrid-php-cli-production-build','path':path,'access':access,'expect':expect}
                proof=kernel_proof(self.plan,self.probe,check,False,True,audit,[])
                verify_kernel(proof,check,self.plan,True)
                audit.finish()
            finally:audit.close()

    def test_complete_owned_abc_collection(self):
        # Disposable fixture image must have original PHP/FPM/nginx/MySQL roles,
        # exact reviewed source policies, test UUIDs and the independently pinned
        # root-owned DB policy. Missing fixture/anchor is failure, never skip/PASS.
        from execution import collect
        import json
        root=Path('/run')/('wpcg-composite-e2e-'+os.urandom(16).hex())
        root.mkdir(mode=0o700)
        config=root/'config.json';config.write_text('{}')
        credentials=os.memfd_create('public-vm-test-db-credentials',os.MFD_CLOEXEC)
        try:
            # Public fixed test account of the disposable VM (vm-provision.py); never production.
            provision=importlib.util.spec_from_file_location('wpcg_vm_provision',HERE/'vm-provision.py')
            module=importlib.util.module_from_spec(provision);provision.loader.exec_module(module)
            os.write(credentials,json.dumps({name:{'user':module.TEST_DB_USER,'password':module.TEST_DB_PASSWORD}
                                            for name in ('production','restore')}).encode())
            os.lseek(credentials,0,os.SEEK_SET)
            self.assertEqual(collect(config,root/'evidence',credentials),__import__('composite').DISPOSABLE_RESULT)
            result=__import__('composite').read_json(root/'evidence/result.json')
            self.assertFalse(result['deployment_consumption_enabled'])
            self.assertIsNone(result['owner_acceptance'])
            self.assertEqual(result['database_anchor_scope'],'DISPOSABLE_TEST_ONLY')
            self.assertEqual(result['result'],__import__('composite').DISPOSABLE_RESULT)
            with self.assertRaises(ValueError):__import__('composite').consumer_admission(result)
        finally:
            os.close(credentials)
        # Retain evidence on success or failure for independent inspection.

    def test_real_python_leaf_symlink(self):
        from composite import metadata
        meta=metadata('/usr/bin/python3')
        require(meta['links'] and meta['resolved']!='/usr/bin/python3','VM must exercise Python leaf symlink')
        audit=Audit()
        try:
            check={'profile':'wpcaregrid-php-cli-production-build','path':'/usr/bin/python3','access':'x','expect':'deny'}
            proof=kernel_proof(self.plan,self.probe,check,False,True,audit,[],meta)
            verify_kernel(proof,check,self.plan,True)
            audit.finish()
        finally:audit.close()


if __name__=='__main__':unittest.main()
