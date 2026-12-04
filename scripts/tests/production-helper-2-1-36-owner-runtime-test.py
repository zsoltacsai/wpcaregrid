import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import unittest
ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('owner_backend34', ROOT / 'scripts/deployment_backend_v2_1_36.py')
B = importlib.util.module_from_spec(spec); sys.modules[spec.name] = B; spec.loader.exec_module(B)


class OwnerRuntime(unittest.TestCase):
    def setUp(self):
        self.previous_host = B.APPLICATION_HOST
        B.APPLICATION_HOST = "wpcaregrid.com"

    def tearDown(self):
        B.APPLICATION_HOST = self.previous_host

    def observed(self):
        return dict(application_environment='production', deployment_environment='production', application_url='https://wpcaregrid.com', debug=False, marketing_profile='production_owner', marketing_enforcement='enforced', staging_admin_qa_enabled=False, database='wpcg_prod_main', version='8.4.13', uuid_sha256='a'*64, server_socket='/run/mysqld/wpcaregrid-production.sock', connection_status='Localhost via UNIX socket', owner_identity_valid=True, owner_database_uuid_sha256='a'*64)

    def test_owner_requires_explicit_application_identity_and_actual_uuid_binding(self):
        from types import SimpleNamespace
        p=SimpleNamespace(name='production')
        B._verify_marketing_environment(p,self.observed())
        for key,value in [('owner_identity_valid',False),('owner_identity_valid',1),('owner_database_uuid_sha256','b'*64),('marketing_profile','staging_active'),('debug',True),('application_environment','staging'),('marketing_enforcement','disabled')]:
            o=self.observed();o[key]=value
            with self.assertRaises(B.DeployRefused,msg=key):B._verify_marketing_environment(p,o)

    def test_marketing_remains_compatible_when_owner_class_is_absent(self):
        from types import SimpleNamespace
        o=self.observed();o.update(marketing_profile='marketing_only',owner_identity_valid=False,owner_database_uuid_sha256=None)
        B._verify_marketing_environment(SimpleNamespace(name='production'),o)

    def test_probe_computes_owner_identity_before_overriding_connection_transport(self):
        self.assertLess(B._RUNTIME_PROBE_TEMPLATE.index('$wpcgOwnerValid='),B._RUNTIME_PROBE_TEMPLATE.index('config(['))
        self.assertIn('owner_identity_valid',B._RUNTIME_PROBE_TEMPLATE)

    def test_manifest_pins_match_actual_sources(self):
        m=json.loads((ROOT/'deploy/release-manifests/production-deployment-helper-2.1.36.json').read_text())
        for field,key in [('entrypoint','entrypoint_sha256'),('backend','backend_sha256'),('transaction_module','transaction_module_sha256'),('environment_contract','environment_contract_sha256'),('controller','controller_sha256'),('root_installer','root_installer_sha256')]:
            self.assertEqual(hashlib.sha256((ROOT/m[field]).read_bytes()).hexdigest(),m[key])

    def test_completed_receipt_allows_dml_but_unsealed_receipt_requires_data_equality(self):
        from types import SimpleNamespace
        identity=SimpleNamespace(mysql_uuid_sha256='a'*64)
        final=dict(schema_sha256='schema',ledger_sha256='ledger',data_sha256='old-data')
        current=dict(mysql_uuid_sha256='a'*64,schema_sha256='schema',ledger_sha256='ledger',data_sha256='new-data',migrations=['migration'])
        self.assertTrue(B._receipt_database_identity_matches(current,final,identity,['migration'],state='COMPLETE'))
        self.assertFalse(B._receipt_database_identity_matches(current,final,identity,['migration'],state='ACCEPTANCE_VERIFIED'))
        for key in ['mysql_uuid_sha256','schema_sha256','ledger_sha256','migrations']:
            foreign=dict(current);foreign[key]=[] if key=='migrations' else 'foreign'
            self.assertFalse(B._receipt_database_identity_matches(foreign,final,identity,['migration'],state='COMPLETE'))

    def test_predecessor_receipt_is_not_accepted_without_exact_raw_pin(self):
        receipt=dict(helper_version='2.1.33',application_sha=B._RESUME_2130_APP,artifact_sha256=B._RESUME_2130_ARTIFACT)
        self.assertFalse(B._receipt_helper_identity(receipt,b'foreign'))
        self.assertTrue(B._receipt_helper_identity(dict(helper_version='2.1.36'),b'own-version'))

    def test_vendor_bridge_matches_real_installed_format_without_rewriting_release(self):
        from types import SimpleNamespace
        raw=B._vendor_bridge_bytes(SimpleNamespace(shared_vendor_dir=Path('/var/lib/wpcaregrid-deploy/production/shared/vendor')))
        self.assertEqual(hashlib.sha256(raw).hexdigest(),'87b50deffeb02833c46b5d0c5ea23ff4d796c3186cd7e6477aba1f90827a6775')
        self.assertIn(b'helper 2.1.33',raw)

    def test_exact_predecessor_release_only(self):
        m=dict(application_sha='5ede15f49a5db70f3230561227ddfff5910548bd',helper_version='2.1.33',helper_sha256='dce7cd9fe88ad9ae4c757b42deda0e3d5107be64b2335189111e1bed54c17b3d')
        args=dict(application_sha=m['application_sha'],artifact_sha256='287384b52db490157880faefe411567d99d722d5d6db7b02c33ead6afdde4a2f',helper_artifact_sha256='f'*64)
        self.assertTrue(B._release_helper_identity(m,**args))
        args['artifact_sha256']='a'*64
        self.assertFalse(B._release_helper_identity(m,**args))


if __name__=='__main__':unittest.main()
