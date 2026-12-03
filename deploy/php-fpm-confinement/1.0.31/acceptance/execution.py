"""One owned collection transaction. No deployment consumer or imported PASS."""
import importlib.util
import os
from pathlib import Path
import secrets
import stat
import subprocess
import time
from composite import (HERE, CONTRACT, DISPOSABLE_RESULT, VERSION, binding, checks, classify, collect_dac,
                       digest, exclusive_json, identity, read_json, require, sha,
                       hardlink_aliases, layout_of, mask_mechanism, socket_target, synthetic_b, verify_candidate, worker_open)
import dbanchor
import seccomp as seccomp_module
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
    """Resolve DB identities from source-pinned trust only (see dbanchor.py).

    The production anchor hash/provenance is pinned in reviewed source from the
    root-console host receipt; collection still HOLDs unless the exact trusted
    file is present on this host. Pinning is not acceptance or consumption. The
    DISPOSABLE_TEST_ONLY definition remains source-reviewed but is never
    consulted while the production anchor is pinned, and the VM provisioner
    refuses before changing the VM.
    """
    contract = read_json(HERE.parent/'contract.json')
    spec = contract['database_policy'].get('disposable_test_anchor') or {}
    provisioner = source_inventory().get(spec.get('provisioner'), '')
    return dbanchor.resolve(contract, provisioner)


def collect(config_path, output_path, credential_fd):
    require(os.geteuid()==0 and identity(os.getpid())['label']=='unconfined',
            'COLLECTION_PREREQUISITE: root unconfined supervisor required')
    # Configuration cannot choose identities or master scope; source policy does.
    # Nonce, boot, times, classifications, loaded hashes and results are observed.
    config=read_json(config_path)
    require(config == {}, 'collection config cannot supply identities or classifications')
    database, db_anchor = database_policy()
    contract = read_json(HERE.parent/'contract.json')
    # The reviewed matrix and both master-scope partitions must validate before
    # any output or target syscall; validate_plan() only compares the plan lists.
    checks()
    source=source_inventory()
    seccomp_module.program_bytes()  # pinned filter bytes must exist and match before any output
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
    # Live B binds this file over the original executable, so its own mode is what the dropped
    # uid sees; the compiler honours the caller's umask (077 produced 0700 and EACCES).
    os.chmod(probe,0o755)
    elf=subprocess.run(['readelf','-l',str(probe)],check=True,capture_output=True,timeout=10).stdout
    require(b'INTERP' not in elf,'probe is not static')
    now=time.time_ns()
    plan={'contract':CONTRACT,'version':VERSION,'run_id':secrets.token_hex(32),
          'boot_id':Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
          'source_sha256':digest(source),'tree_sha256':digest(source),
          'profile_sha256':digest({k:v for k,v in source.items() if k.startswith('apparmor/')}),
          'loaded_profile_sha256':digest(policy_before),'probe_sha256':sha(probe),
          'seccomp_filter_sha256':seccomp_module.rule()['filter_sha256'],
          'start_ns':now,'end_ns':now+960_000_000_000,'masked_roots':namespace_module().MASKS,
          'master_scope_checks':contract['master_scope_checks'],
          'master_scope_allow_checks':contract['master_scope_allow_checks'],
          'database':database,'database_policy':db_anchor}
    plan['plan_sha256']=digest(plan)
    __import__('composite').validate_plan(plan)
    exclusive_json(output/'plan.json',plan)
    frozen=None
    audit=None; resources=None; cleanup=None; failure=None; rows=[]; live={}
    try:
        # The dump capability is measured once, on this kernel, before any row; it
        # decides which attestation mode every seccomp row must use.
        live['seccomp']=dict(seccomp_module.dump_capability(),binding=binding(plan))
        exclusive_json(output/'seccomp-capability.json',live['seccomp'])
        audit=Audit()
        resources=runtime.Resources(plan)
        inv_before=runtime.bridge().collect_inventory(plan)
        runtime.bridge().verify_inventory(inv_before,plan)
        live['original_services_before']=runtime.bridge().attest_original_services(inv_before,plan)
        live['service_masters']=runtime.bridge().attest_service_masters(inv_before,plan)
        # Every selected master/worker must be an actual process in the complete
        # inventory, with an exact enforced service attachment.
        matrix=read_json(HERE/'legacy-matrix.json')
        roles=runtime.bridge().service_roles(inv_before['raw'],matrix)
        role_of={profile:role for role,profile in matrix['role_profiles'].items()}
        host_ns=os.readlink('/proc/self/ns/mnt')
        frozen=FrozenServices(inv_before['raw'],matrix)
        frozen.acquire()
        for key,check in checks().items():
            # CLI profiles run from a root console in the host namespace, not inside a
            # service unit: their A witness uses the observed production worker
            # credentials in the host namespace, so a unit mask never applies to them.
            role=role_of.get(check['profile'],'production')
            worker=identity(roles[role]['workers'][0]['pid'])
            witness=collect_dac(check,worker['pid'],frozen,
                                'worker' if check['profile'] in role_of else 'host')
            deny_scope=key in plan['master_scope_checks']
            allow_scope=key in plan['master_scope_allow_checks']
            scoped=deny_scope or allow_scope
            if scoped:
                # Reviewed-unit master scope: the actual observed master (uid/gid 33,
                # no capability for FPM) plus a separate zero-capability root DAC
                # witness in the host namespace. B stays a synthetic uid 0 proof.
                require(check['profile'] in role_of,'master scope without a service role')
                master=identity(roles[role_of[check['profile']]]['master']['pid'])
                witness['master']=master
                witness['master_call']=worker_open(check['path'],check['access'],master)
                witness['root_call']=worker_open(check['path'],check['access'],
                                                 {'pid':None,'uids':[0]*4,'gids':[0]*4,'groups':[],
                                                  'mnt_ns':host_ns})
                require(master==identity(master['pid']),'master churn')
                attested=live['service_masters']['masters'][role_of[check['profile']]]
                require((master['pid'],master['start_ticks'])==(attested['pid'],attested['start_ticks']),
                        'row master differs from attested master')
            category=classify(check,witness,deny_scope,allow_scope)
            kernel=None
            mode=None
            master_row=category=='master_scope'
            if category!='absent':
                mode=synthetic_b(check,witness,category)
                kernel=kernel_proof(plan,probe,check,master_row,mode,audit,worker['groups'],layout_of(witness))
            if kernel is not None and not kernel['synthetic']:
                expected=witness['pre']['objects'][-1]
                require(kernel['raw_confined']['target_identity']==
                        {k:expected[k] for k in ('dev','ino','ctime_ns')},
                        'A/B live target namespace identity differs')
            aliases={}
            if category!='absent':
                # Every further name of a hardlinked target needs its own synthetic B
                # denial (same profile/access/scope); one surviving name is a HOLD.
                for name in hardlink_aliases(check,witness):
                    try:
                        aliases[name]=kernel_proof(plan,probe,{**check,'path':name},master_row,True,audit,
                                                   worker['groups'],{'links':[],'resolved':name,
                                                   'objects':[{'path':name,'mode':stat.S_IFREG|0o644}]})
                    except ValueError as exc:
                        raise ValueError('hardlink alias not denied: '+key+' via '+name+': '+str(exc)) from None
            rows.append({'id':key,'binding':binding(plan),'class':category,'A':witness,'B':kernel,
                         'B_aliases':aliases,'synthetic_b':mode,
                         'mask_mechanism':(mask_mechanism(check,witness)
                                           if category in {'systemd_masked','master_scope'} else None),
                         'socket_target':None if category=='absent' else socket_target(witness)})
            exclusive_json(output/('row-'+str(len(rows))+'.json'),rows[-1])
        group_sets={tuple(identity(p['pid'])['groups']) for found in roles.values() for p in found['workers']}
        require(len(group_sets)==1,'live worker group sets differ; separate plans required')
        groups=list(next(iter(group_sets)))
        resources.frozen = frozen.snapshot()
        live['dynamic']=runtime.collect_dynamic(plan,probe,inv_before['raw'],audit,resources,groups)
        exclusive_json(output/'C-dynamic.json',live['dynamic'])
        live['database']=runtime.collect_database(plan,credential_fd,audit,groups)
        exclusive_json(output/'C-database.json',live['database'])
        # The SCM sender and any other forked witness are transients of this
        # transaction, not services. End and reap them while the freeze still
        # holds, so the frozen after-inventory contains exactly the reviewed
        # services and equals the before inventory. Only the exact recorded
        # (pid, start_ticks) pairs are stopped; a foreign same-uid process still
        # fails validate_services().
        live['children_stopped']=resources.stop_children('before-after-inventory')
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
        # Re-measure the dump capability in this same process; a row cannot have
        # chosen an attestation mode that the kernel no longer supports.
        remeasured=dict(seccomp_module.dump_capability(force=True),binding=binding(plan))
        require(remeasured==live['seccomp'],'seccomp dump capability changed during collection')
        # Retain the exact verifier input before verification. evidence.json is
        # only written after a successful transaction, so without this a failure
        # artifact cannot be replayed: the inventories, service attestations,
        # policy snapshots and thaw record exist only in this live dict. This is
        # an untrusted reproduction input, never evidence of a PASS.
        exclusive_json(output/'verifier-input.json',
                       {'plan':plan,'rows':rows,'cleanup':cleanup,'live':live})
        # Only this in-process transaction may emit a fresh composite PASS. The
        # offline JSON verifier has no admission authority, even for valid data.
        verify_candidate(plan,rows,cleanup,live)
        require(time.time_ns()<=plan['end_ns'],'collection exceeded deadline')
        require(sha(probe)==plan['probe_sha256'] and source_inventory()==source,'source/probe churn')
        evidence={'plan':plan,'rows':rows,'cleanup':cleanup,'live':live}
        exclusive_json(output/'evidence.json',evidence)
        token=CONTRACT if db_anchor['scope']==dbanchor.SCOPE_PRODUCTION else DISPOSABLE_RESULT
        exclusive_json(output/'result.json',{'result':token,'evaluated_contract':CONTRACT,'run_id':plan['run_id'],
                       'evidence_sha256':digest(evidence),'deployment_consumption_enabled':False,
                       'owner_acceptance':None,'live_acceptance':'NOT_RUN',
                       'database_anchor_scope':db_anchor['scope']})
        # A DISPOSABLE_TEST_ONLY run returns a distinct token, never the PASS string.
        return token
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
