"""One owned collection transaction. No deployment consumer or imported PASS."""
import importlib.util
import os
from pathlib import Path
import secrets
import stat
import subprocess
import time
from composite import (HERE, CONTRACT, VERSION, binding, checks, classify, collect_dac,
                       digest, exclusive_json, identity, read_json, require, sha,
                       socket_target, synthetic_b, verify_candidate, worker_open)
from hostproof import policy_snapshot, FrozenServices
from supervisor import Audit, kernel_proof, namespace_module


def load_runtime():
    spec=importlib.util.spec_from_file_location('composite_live_runtime',HERE/'live-runtime.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


def source_inventory():
    result={}
    for line in (HERE.parent/'SHA256SUMS').read_text().splitlines():
        expected,name=line.split('  ',1)
        require(name not in result and '..' not in Path(name).parts and not Path(name).is_absolute(),
                'unsafe source inventory')
        require(sha(HERE.parent/name)==expected,'source pin mismatch: '+name)
        result[name]=expected
    actual={str(p.relative_to(HERE.parent)) for p in HERE.parent.rglob('*')
            if p.is_file() and p.name!='SHA256SUMS' and '__pycache__' not in p.parts}
    require(set(result)==actual,'unmanifested source file')
    lineage=read_json(HERE.parent/'LINEAGE.json')
    for name,pin in lineage['external_files'].items():
        require(sha(HERE.parent.parent/'1.0.30'/'acceptance'/name)==pin,
                'external producer dependency changed: '+name)
    for name,pin in lineage.get('predecessor_policy_files',{}).items():
        require(sha(HERE.parent.parent/'1.0.30'/name)==pin, 'predecessor policy changed')
    for name,pin in lineage.get('policy_files',{}).items():
        require(result[name]==pin, 'audited policy source pin changed')
    for name,pin in lineage['files'].items():
        require(result[name]==pin,'immutable predecessor copy changed')
    return result


def database_policy():
    anchor = read_json(HERE.parent/'contract.json')['database_policy']
    require(isinstance(anchor['sha256'], str) and
            __import__('re').fullmatch(r'[0-9a-f]{64}', anchor['sha256']) and
            isinstance(anchor['provenance'], str) and anchor['provenance'].strip(),
            'COLLECTION_PREREQUISITE: independently reviewed DB policy hash/provenance missing')
    path = Path(anchor['path'])
    for component in [path, *path.parents]:
        st = component.lstat()
        require(st.st_uid == 0 and not st.st_mode & 0o022 and not stat.S_ISLNK(st.st_mode),
                'DB policy trust path is writable or symlinked')
    require(sha(path) == anchor['sha256'], 'DB policy trusted hash mismatch')
    policy = read_json(path)
    require(set(policy) == {'database', 'provenance'} and
            policy['provenance'] == anchor['provenance'], 'DB policy provenance mismatch')
    require(set(policy['database']) == {'production','restore'}, 'DB policy instances')
    for value in policy['database'].values():
        require(set(value) == {'uuid','executable_sha256'} and
                __import__('re').fullmatch(r'[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}',value['uuid']) and
                __import__('re').fullmatch(r'[0-9a-f]{64}',value['executable_sha256']), 'DB policy identity')
    return policy['database'], anchor


def collect(config_path, output_path, credential_fd):
    require(os.geteuid()==0 and identity(os.getpid())['label']=='unconfined',
            'COLLECTION_PREREQUISITE: root unconfined supervisor required')
    # Configuration cannot choose identities or root scope; source policy does.
    # Nonce, boot, times, classifications, loaded hashes and results are observed.
    config=read_json(config_path)
    require(config == {}, 'collection config cannot supply identities or classifications')
    database, db_anchor = database_policy()
    contract = read_json(HERE.parent/'contract.json')
    source=source_inventory()
    runtime=load_runtime()
    policy_before=policy_snapshot()
    output=Path(output_path).absolute()
    require(not output.exists() and not output.is_symlink(),'output already exists')
    parent=output.parent.stat()
    require(parent.st_uid==0 and not parent.st_mode & 0o022 and not output.parent.is_symlink(),
            'output parent must be root owned and not group/world writable')
    output.mkdir(mode=0o700)
    probe=output/'static-probe'
    subprocess.run(['cc','-O2','-Wall','-Wextra','-Werror','-static',str(HERE/'probe.c'),'-o',str(probe)],
                   check=True,capture_output=True,timeout=60)
    elf=subprocess.run(['readelf','-l',str(probe)],check=True,capture_output=True,timeout=10).stdout
    require(b'INTERP' not in elf,'probe is not static')
    now=time.time_ns()
    plan={'contract':CONTRACT,'version':VERSION,'run_id':secrets.token_hex(32),
          'boot_id':Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
          'source_sha256':digest(source),'tree_sha256':digest(source),
          'profile_sha256':digest({k:v for k,v in source.items() if k.startswith('apparmor/')}),
          'loaded_profile_sha256':digest(policy_before),'probe_sha256':sha(probe),
          'start_ns':now,'end_ns':now+960_000_000_000,'masked_roots':namespace_module().MASKS,
          'root_master_checks':contract['root_master_checks'],'database':database,
          'database_policy':db_anchor}
    plan['plan_sha256']=digest(plan)
    __import__('composite').validate_plan(plan)
    exclusive_json(output/'plan.json',plan)
    frozen=None
    audit=None; resources=None; cleanup=None; failure=None; rows=[]; live={}
    try:
        audit=Audit()
        resources=runtime.Resources(plan)
        inv_before=runtime.bridge().collect_inventory(plan)
        runtime.bridge().verify_inventory(inv_before,plan)
        live['original_services_before']=runtime.bridge().attest_original_services(inv_before,plan)
        # Every selected master/worker must be an actual process in the complete
        # inventory, with an exact enforced service attachment.
        matrix=read_json(HERE/'legacy-matrix.json')
        processes=inv_before['raw']['processes']
        frozen=FrozenServices(inv_before['raw'],matrix)
        frozen.acquire()
        for key,check in checks().items():
            service_profile=(check['profile'] if check['profile'] in matrix['role_profiles'].values()
                             else 'wpcaregrid-php-fpm-production')
            workers=[p for p in processes if p['label']==service_profile+' (enforce)' and p['uids']==[33]*4]
            require(workers,'missing actual worker')
            worker=identity(workers[0]['pid'])
            witness=collect_dac(check,worker['pid'],frozen)
            root=key in plan['root_master_checks']
            if root:
                masters=[p for p in processes if p['label']==check['profile']+' (enforce)' and p['uids']==[0]*4]
                require(len(masters)==1,'root scope requires one actual exact-profile root master')
                master=identity(masters[0]['pid'])
                witness['root_master']=master
                witness['root_call']=worker_open(check['path'],check['access'],master)
                require(master==identity(master['pid']),'root master churn')
            category=classify(check,witness,root)
            kernel=None
            mode=None
            if category!='absent':
                mode=synthetic_b(check,witness,category)
                kernel=kernel_proof(plan,probe,check,root,mode,audit,worker['groups'],witness['pre'])
            if kernel is not None and not kernel['synthetic']:
                expected=witness['pre']['objects'][-1]
                require(kernel['raw_confined']['target_identity']==
                        {k:expected[k] for k in ('dev','ino','ctime_ns')},
                        'A/B live target namespace identity differs')
            rows.append({'id':key,'binding':binding(plan),'class':category,'A':witness,'B':kernel,
                         'synthetic_b':mode,
                         'socket_target':None if category=='absent' else socket_target(witness)})
            exclusive_json(output/('row-'+str(len(rows))+'.json'),rows[-1])
        group_sets={tuple(identity(p['pid'])['groups']) for p in processes if p['uids']==[33]*4}
        require(len(group_sets)==1,'live worker group sets differ; separate plans required')
        groups=list(next(iter(group_sets)))
        resources.frozen = frozen.snapshot()
        live['dynamic']=runtime.collect_dynamic(plan,probe,inv_before['raw'],audit,resources,groups)
        exclusive_json(output/'C-dynamic.json',live['dynamic'])
        live['database']=runtime.collect_database(plan,credential_fd,audit,groups)
        exclusive_json(output/'C-database.json',live['database'])
        live['frozen_services']=frozen.snapshot()
        inv_after=runtime.bridge().collect_inventory(plan)
        runtime.bridge().verify_inventory_pair(inv_before,inv_after,plan)
        live['original_services_after']=runtime.bridge().attest_original_services(inv_after,plan)
        require(live['original_services_before']==live['original_services_after'],
                'original service executable/identity changed')
        require(frozen.snapshot() == live['frozen_services'], 'freeze inventory changed')
        live['thaw']=frozen.release(); frozen=None
        cleanup=resources.finish(False); resources=None
        require(database_policy() == (database, db_anchor), 'DB policy changed')
        require(policy_before==policy_snapshot(),'loaded policy/source changed during collection')
        raw_audit=audit.finish()
        exclusive_json(output/'audit-raw.json',raw_audit)
        audit.close(); audit=None
        cleanup['audit_capture_complete']=True
        exclusive_json(output/'cleanup.json',cleanup)
        live.update(binding=binding(plan),before=inv_before,after=inv_after,
                    policy_before=policy_before,policy_after=policy_before,audit=raw_audit)
        # Only this in-process transaction may emit a fresh composite PASS. The
        # offline JSON verifier has no admission authority, even for valid data.
        verify_candidate(plan,rows,cleanup,live)
        require(time.time_ns()<=plan['end_ns'],'collection exceeded deadline')
        require(sha(probe)==plan['probe_sha256'] and source_inventory()==source,'source/probe churn')
        evidence={'plan':plan,'rows':rows,'cleanup':cleanup,'live':live}
        exclusive_json(output/'evidence.json',evidence)
        exclusive_json(output/'result.json',{'contract':CONTRACT,'run_id':plan['run_id'],
                       'evidence_sha256':digest(evidence),'deployment_consumption_enabled':False,
                       'owner_acceptance':None})
        return CONTRACT
    except BaseException as exc:
        failure=exc
        raise
    finally:
        finalization_errors=[]
        if frozen is not None:
            try:
                exclusive_json(output/'thaw.json',frozen.release())
            except BaseException as thaw_error:
                exclusive_json(output/'thaw-failure.json',{'reason':str(thaw_error),
                               'journal':getattr(frozen,'thaw_journal',[])})
                finalization_errors.append('HARD_FAILURE: services may remain frozen; see thaw-failure.json')
        if resources is not None:
            try:
                cleanup=resources.finish(False)
            except BaseException as cleanup_error:
                exclusive_json(output/'cleanup-failure.json',{'error':type(cleanup_error).__name__,
                                                              'reason':str(cleanup_error)})
                finalization_errors.append('cleanup failed: '+str(cleanup_error))
        if cleanup is not None and not (output/'cleanup.json').exists():
            exclusive_json(output/'cleanup.json',cleanup)
        if audit is not None:
            try:
                audit.drain()
                exclusive_json(output/'audit-raw.json',{'records':audit.records,
                               'status_before':audit.before,'status_after':audit.status()})
            except BaseException as audit_error:
                finalization_errors.append('audit finalization failed: '+str(audit_error))
            finally:
                audit.close()
        if failure is not None:
            exclusive_json(output/'collection-failure.json',{'code':'COLLECTION_FAILED',
                           'error':type(failure).__name__,'reason':str(failure)})
        if finalization_errors:
            exclusive_json(output/'finalization-failure.json',{'errors':finalization_errors})
            raise RuntimeError('; '.join(finalization_errors)) from failure
