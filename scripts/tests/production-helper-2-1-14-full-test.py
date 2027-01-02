#!/usr/bin/env python3
"""Focused 2.1.14 production-only confinement and integrity regression tests."""
import hashlib, importlib.util, json, re, subprocess, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
SOURCE_BASE='78e94475347be50e9a4c4f3aa61e1d635f3661e4'  # exact merged base-branch commit
def load(name,path):
 spec=importlib.util.spec_from_file_location(name,ROOT/path); mod=importlib.util.module_from_spec(spec); import sys;sys.modules[name]=mod;spec.loader.exec_module(mod);return mod
C=load('contract2114','scripts/deployment_environment_contract_2_1_14.py')
B=load('backend2114','scripts/deployment_backend_v2_1_14.py')
PKG=ROOT/'deploy/php-fpm-confinement/1.0.24'
class ConfinementContract(unittest.TestCase):
 def test_package_pin_is_exact_and_immutable(self):
  pin=C.confinement_pin();self.assertEqual(pin.package_version,'1.0.24');self.assertEqual(len(pin.file_sha256),9)
  sums={line.split('  ',1)[1]:line.split('  ',1)[0] for line in (PKG/'SHA256SUMS').read_text().splitlines()}
  self.assertEqual(hashlib.sha256((PKG/'SHA256SUMS').read_bytes()).hexdigest(),pin.sha256sums_sha256)
  for target,digest in pin.file_sha256.items():
   local=json.loads((PKG/'binding.json').read_text())['installed_files'][target]
   self.assertEqual(sums[local],digest)
 def test_package_tree_is_the_exact_merged_1_0_24_tree(self):
  pin=C.confinement_pin()
  self.assertEqual(pin.package_tree,'ba9968b3b545a4fe8893d675bb771b8400d3cf70')
  tree=subprocess.run(['git','rev-parse','HEAD:deploy/php-fpm-confinement/1.0.24'],cwd=ROOT,text=True,capture_output=True,check=True).stdout.strip()
  self.assertEqual(tree,pin.package_tree)
  binding=json.loads((PKG/'binding.json').read_text())
  self.assertEqual(binding['package_version'],pin.package_version)
  self.assertEqual(sorted(binding['services']),sorted(C.REQUIRED_ROLES))
  self.assertEqual(list(binding['rules']['transient_classes']),list(C.TRANSIENT_CLASSES))
 def test_manifest_identity_and_inert_defaults(self):
  m=json.loads((ROOT/'deploy/release-manifests/production-deployment-helper-2.1.14.json').read_text())
  self.assertEqual((m['helper_version'],m['supersedes_helper_version']),('2.1.14','2.1.12'))
  self.assertEqual(m['php_fpm_confinement_pin']['package_version'],'1.0.24')
  self.assertEqual(m['php_fpm_confinement_pin']['package_tree'],C.confinement_pin().package_tree)
  self.assertEqual(m['php_fpm_confinement_pin']['services'],list(C.REQUIRED_ROLES))
  self.assertEqual(m['php_fpm_confinement_pin']['transients'],list(C.TRANSIENT_ROLES))
  self.assertEqual(m['phase_b_default'],'DISABLED')
  self.assertEqual(m['production_activation'],'BLOCKED_UNTIL_CONFINEMENT_PIN_APPROVED_POLICY_AND_RECOVERY_EVIDENCE')
 def test_required_roles_and_forbidden_sentinel(self):
  self.assertEqual(C.REQUIRED_ROLES,('production','nginx'))
  self.assertIn('php8.5-fpm.service',C.INVENTORY_SERVICE_UNITS)
  self.assertNotIn('php8.5-fpm.service',[x.unit for x in C.CONFINEMENT_SERVICES.values()])
  self.assertEqual(C.SERVING_ROLES,('production','nginx'))
  self.assertFalse(C.JOB_ROLES)
 def test_unknown_service_observation_fails_closed(self):
  with self.assertRaises(C.EnvironmentRefused): C._verify_services({'production':{},'nginx':{},'staging-next':{}})
 def test_package_binding_digest_is_carried_by_helper_artifacts(self):
  digest=C.confinement_binding_sha256()
  for path in ('scripts/install_production_helper_2_1_14.py','scripts/production_deploy_controller_2_1_14.py'):
   self.assertIn(f'CONFINEMENT_BINDING_SHA256 = "{digest}"',(ROOT/path).read_text())
  manifest=json.loads((ROOT/'deploy/release-manifests/production-deployment-helper-2.1.14.json').read_text())
  self.assertEqual(manifest['php_fpm_confinement_pin']['binding_sha256'],digest)
 def test_secret_and_route_gates_are_separate(self):
  m=json.loads((PKG/'acceptance/matrix.json').read_text())['production_fence']
  self.assertEqual(m['secret_creation_requires'],['peer_live_acceptance_pass'])
  self.assertIn('database_application_gate_pass',m['route_opening_requires'])
  self.assertIn('separate_owner_route_go',m['route_opening_requires'])
  self.assertEqual(m['production_jobs'],'fenced_until_separate_approved_plan')
 def _service_observation(self,role,label):
  binding=C.CONFINEMENT_SERVICES[role]
  return {'unit':binding.unit,'load_state':'loaded','active_state':'active',
          'main_pid':4200+list(C.REQUIRED_ROLES).index(role),
          'main_label':label,'apparmor_profile_property':binding.apparmor_profile,
          'loaded_profile_mode':'enforce'}
 def _services_observation(self,labels=None):
  labels=labels or {}
  return {role:self._service_observation(role,labels.get(role,f'{C.CONFINEMENT_SERVICES[role].apparmor_profile} (enforce)')) for role in C.REQUIRED_ROLES}
 def _peer_observation(self,role,label,pid=5100):
  binding=C.CONFINEMENT_SERVICES[role];exe=sorted(C.CLASS_EXECUTABLES[role])[0]
  return {'pid':pid,'starttime':70,'uids':[33,33,33,33],'gids':[33,33,33,33],'groups':[33],
          'ppid':1,'state':'S','comm':'php-fpm','exe':exe,'argv0':exe,
          'cmdline_sha256':hashlib.sha256(b'php-fpm').hexdigest(),
          'cgroup':f'/system.slice/{binding.unit}','unit':binding.unit,'label':label,'fds':[]}
 def _service_member_observation(self,services):
  return {'complete':True,'incomplete_reasons':[],
          'processes':[self._peer_observation(role,services[role]['main_label'],services[role]['main_pid']) for role in C.REQUIRED_ROLES]}
 def test_contract_accepts_only_exact_direct_or_unconfined_stack_enforce_labels(self):
  accepted=(lambda profile:f'{profile} (enforce)',lambda profile:f'unconfined//&{profile} (enforce)')
  rejected=(lambda profile:f'{profile} (complain)',lambda profile:f'unconfined//&{profile} (complain)',
            lambda profile:f'other//&{profile} (enforce)',lambda profile:f'unconfined//&{profile}//&extra (enforce)',
            lambda profile:f'{profile}-probe (enforce)',lambda profile:'unconfined',lambda profile:profile)
  for role in C.REQUIRED_ROLES:
   profile=C.CONFINEMENT_SERVICES[role].apparmor_profile
   for form in accepted:
    label=form(profile)
    with self.subTest(role=role,label=label):
     C._verify_services(self._services_observation({role:label}))
     self.assertEqual(C._classify_peer(self._peer_observation(role,label),{}),role)
   for form in rejected:
    label=form(profile)
    with self.subTest(role=role,label=label):
     with self.assertRaises(C.EnvironmentRefused):C._verify_services(self._services_observation({role:label}))
     with self.assertRaises(C.EnvironmentRefused):C._classify_peer(self._peer_observation(role,label),{})
 def test_service_members_accept_the_same_two_labels_and_refuse_other_stacks(self):
  services=self._services_observation({role:f'unconfined//&{C.CONFINEMENT_SERVICES[role].apparmor_profile} (enforce)' for role in C.REQUIRED_ROLES})
  members=self._service_member_observation(services)
  C._verify_service_members(members,services,members)
  for role in C.REQUIRED_ROLES:
   profile=C.CONFINEMENT_SERVICES[role].apparmor_profile
   for label in (f'other//&{profile} (enforce)',f'unconfined//&{profile}//&extra (enforce)',f'{profile}-probe (enforce)',f'{profile} (complain)'):
    altered=json.loads(json.dumps(members))
    altered['processes'][list(C.REQUIRED_ROLES).index(role)]['label']=label
    with self.subTest(role=role,label=label),self.assertRaises(C.EnvironmentRefused):
     C._verify_service_members(altered,services,altered)
 def test_required_ci_jobs_match_release_admission_and_workflow(self):
  import ast
  admission=ast.parse((ROOT/'scripts/release_admission_v3.py').read_text())
  expected=next(tuple(ast.literal_eval(node.value)) for node in admission.body if isinstance(node,ast.Assign)
                and any(getattr(target,'id',None)=='REQUIRED_CI_JOBS' for target in node.targets))
  self.assertEqual(B.REQUIRED_CI_JOBS,expected)
  self.assertEqual(expected,('Quality (lint, style, dependencies, build, secrets)',
                             'Connector tests in WordPress (PHP 8.4, sqlite)',
                             'Connector tests in WordPress (PHP 8.4, mysql)',
                             'Connector tests in WordPress (PHP 8.4, mariadb)',
                             'Server tests (PHP 8.5, mysql)','Server SQLite regression gate (PHP 8.5)'))
  workflow=(ROOT/'.github/workflows/ci.yml').read_text()
  literal={match.group(1).strip().strip('\'"') for match in re.finditer(r'^    name:\s*(.+)$',workflow,re.M)
           if '${{' not in match.group(1)}
  legacy=set(re.findall(r"legacy_check_name:\s*'([^']+)'",workflow))
  server=workflow.split('\n  server:\n',1)[1].split('\n  sqlite_regressions:\n',1)[0]
  self.assertIn('name: Server tests (PHP ${{ matrix.php }}, mysql)',server)
  self.assertIn("php: ['8.5']",server)
  # The name a job carries when it runs (docs/CI_RUNNER_TIME.md).
  conditional=set(re.findall(r"(?m)^    name: \$\{\{ needs\.plan\.outputs\.reuse == 'true' && 'Not run again' \|\| '([^']+)' \}\}$",workflow))
  resolved=literal|legacy|conditional|{'Server tests (PHP 8.5, mysql)'}
  self.assertTrue(set(expected)<=resolved,sorted(set(expected)-resolved))
  self.assertNotIn('Server tests (PHP 8.4, mysql)',B.REQUIRED_CI_JOBS)
  self.assertNotIn('Server SQLite regression gate (PHP 8.4)',B.REQUIRED_CI_JOBS)
 def test_collector_scans_unknown_default_fpm_cgroup(self):
  src=(ROOT/'scripts/deployment_backend_v2_1_14.py').read_text()
  self.assertIn('INVENTORY_SERVICE_UNITS',src)
  self.assertIn('php8.5-fpm.service',C.INVENTORY_SERVICE_UNITS)
  self.assertIn('service_members',src)
 def test_published_predecessors_match_base_branch(self):
  changed=subprocess.run(['git','diff','--name-only',SOURCE_BASE,'HEAD','--','deploy/php-fpm-confinement/1.0.7','scripts/deployment_backend_v2_1_6.py','scripts/deployment_environment_contract_2_1_6.py','scripts/install_production_helper_2_1_6.py','scripts/production_deploy_controller_2_1_6.py','scripts/wpcaregrid-deploy-production-priv-2_1_6.py','deploy/release-manifests/production-deployment-helper-2.1.6.json','deploy/php-fpm-confinement/1.0.12','scripts/wpcaregrid-deploy-production-priv-2_1_11.py','scripts/deployment_backend_v2_1_11.py','scripts/deployment_environment_contract_2_1_11.py','scripts/production_deploy_controller_2_1_11.py','scripts/install_production_helper_2_1_11.py','deploy/release-manifests/production-deployment-helper-2.1.11.json','docs/PRODUCTION_HELPER_INSTALL_2_1_11.md','scripts/wpcaregrid-deploy-production-priv-2_1_12.py','scripts/deployment_backend_v2_1_12.py','scripts/deployment_environment_contract_2_1_12.py','scripts/production_deploy_controller_2_1_12.py','scripts/install_production_helper_2_1_12.py','scripts/deployment_transaction_v2.py','deploy/release-manifests/production-deployment-helper-2.1.12.json','docs/PRODUCTION_HELPER_INSTALL_2_1_12.md'],cwd=ROOT,text=True,capture_output=True,check=True).stdout
  self.assertEqual(changed,'')
 def test_helper_sources_and_manifest_hashes(self):
  m=json.loads((ROOT/'deploy/release-manifests/production-deployment-helper-2.1.14.json').read_text())
  paths={'entrypoint_sha256':'scripts/wpcaregrid-deploy-production-priv-2_1_14.py','backend_sha256':'scripts/deployment_backend_v2_1_14.py','transaction_module_sha256':'scripts/deployment_transaction_v2_1_14.py','environment_contract_sha256':'scripts/deployment_environment_contract_2_1_14.py','release_review_policy_sha256':'scripts/release_review_policy_v3_1.py','controller_sha256':'scripts/production_deploy_controller_2_1_14.py','root_installer_sha256':'scripts/install_production_helper_2_1_14.py'}
  for k,p in paths.items():self.assertEqual(m[k],hashlib.sha256((ROOT/p).read_bytes()).hexdigest(),k)
if __name__=='__main__':unittest.main(verbosity=2)
