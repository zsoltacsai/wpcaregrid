#!/usr/bin/env python3
"""deploy_release-level no-DDL / DBA-handoff paths. Synthetic: every host seam is replaced,
the durable transaction coordinator and the journal are real. No host claims."""
import contextlib, importlib.util, json, os, pathlib, sys, unittest
from types import SimpleNamespace
from unittest import mock
p = pathlib.Path(__file__).with_name('production-helper-2-1-42-dba-handoff-resume-test.py')
s = importlib.util.spec_from_file_location('handoff36_dr', p); m = importlib.util.module_from_spec(s)
sys.modules[s.name] = m; s.loader.exec_module(m)
B = m.BACKEND
NO_DDL_MANIFEST = {"database_scope": "none", "database_rehearsal_required": True,
                   "database_migrations": [], "files_sha256": "d" * 64}


class DeployHarness:
    """One deploy_release invocation over the real journal, with every host seam faked."""

    def __init__(self, test, *, manifest=None, migrations=None):
        self.test = test
        self.h = m.HandoffHarness(test)
        self.manifest = dict(manifest or NO_DDL_MANIFEST)
        self.migrations = migrations
        root = self.h.root
        for name in ("releases", "inbox", "receipts", "incoming"):
            (root / name).mkdir(mode=0o700 if name == "incoming" else 0o755)
        (root / "incoming").chmod(0o700)
        (root / "releases" / m.APPLICATION_SHA).mkdir()
        archive = b"synthetic-archive"
        self.archive_sha = __import__("hashlib").sha256(archive).hexdigest()
        (root / "inbox" / f"{m.APPLICATION_SHA}.tar").write_bytes(archive)
        prof = self.h.profile
        prof.name = "production"
        prof.allowed_uid = os.getuid()
        prof.transfer_uid = 0
        prof.expected_owner_uid = 0
        prof.incoming_dir = root / "incoming"
        prof.releases_dir = root / "releases"
        prof.inbox_dir = root / "inbox"
        prof.receipts_dir = root / "receipts"
        prof.application_link = root / "current"
        prof.acceptance_urls = ()
        prof.helper_artifact_sha256 = "a" * 64
        self.calls = {"symlink": 0, "reload": 0, "remove_gate": 0}
        self.faults = {}
        self.seen = {}
        self.receipts = []
        self.vendor_calls = []
        self.previous_sha = "b" * 40

    def journal(self):
        files = sorted((self.h.root / "state").glob("db-release-*.json"))
        return json.loads(files[0].read_text()) if files else None

    def _fault(self, name):
        """faults[name] = error, or (skip, error) to let the first `skip` calls through."""
        fault = self.faults.get(name)
        if fault is None:
            return
        skip, error = fault if isinstance(fault, tuple) else (0, fault)
        self.seen[name] = self.seen.get(name, 0) + 1
        if self.seen[name] > skip:
            raise error

    def patches(self):
        h, calls = self.h, self.calls
        previous_path = h.root / "previous"
        previous_path.mkdir(exist_ok=True)
        real_prepare = B._prepare_phase_b_database

        def prepare(profile, release, **kwargs):
            if self.migrations is not None:
                kwargs["migrations"] = self.migrations
            return real_prepare(profile, release, **kwargs)

        def atomic(*_a, **_k):
            calls["symlink"] += 1

        def reload(*_a, **_k):
            calls["reload"] += 1
            self._fault("reload")

        def remove_gate(*_a, **_k):
            calls["remove_gate"] += 1
            self._fault("remove_gate")

        def fences(*_a, **_k):
            self._fault("fences")
            return "f" * 64

        def acceptance(_profile):
            self._fault("acceptance")
            return True, (200,), ()

        def vendor_rule(_profile, release_dir, **kwargs):
            # 2.1.42: the exact rule is recorded with the symlink count at the time of the call.
            self.vendor_calls.append((pathlib.Path(release_dir).name, kwargs, calls["symlink"]))
            if not kwargs.get("released"):
                self._fault("vendor_exact")
            return {}

        def write_receipt(_profile, receipt):
            self.receipts.append(receipt)
            return h.root / "receipts" / "r.json", "e" * 64

        patches = list(h.patches()) + [
            mock.patch.object(B, "_safe_profile", lambda *_a, **_k: None),
            mock.patch.object(B, "_verify_directory_chain", lambda *_a, **_k: None),
            mock.patch.object(B, "_verify_php_fpm_confinement", lambda *_a, **_k: None),
            mock.patch.object(B, "_current_release",
                              lambda _p, *, released: (self.previous_sha, previous_path, {"database/migrations/x": "1"})),
            mock.patch.object(B, "_basic_auth_header", lambda *_a, **_k: None),
            mock.patch.object(B, "_verify_runtime", lambda *_a, **_k: {"php": "t"}),
            mock.patch.object(B, "_read_regular_nofollow", lambda path, **_k: pathlib.Path(path).read_bytes()),
            mock.patch.object(B, "_verify_inactive_release_candidate", lambda *_a, **_k: dict(self.manifest)),
            mock.patch.object(B, "_prepare_application_bootstrap", lambda *_a, **_k: None),
            mock.patch.object(B, "_verify_candidate_shared_links", lambda *_a, **_k: ()),
            mock.patch.object(B, "_prepare_phase_b_database", prepare),
            mock.patch.object(B, "_verify_generated_bootstrap_caches", lambda *_a, **_k: None),
            mock.patch.object(B, "_atomic_symlink", atomic),
            mock.patch.object(B, "_verify_release_vendor", vendor_rule),
            mock.patch.object(B, "_verify_generation_for_lock", vendor_rule),
            mock.patch.object(B, "_reload_php_fpm", reload),
            mock.patch.object(B, "_remove_maintenance_gate", remove_gate),
            mock.patch.object(B, "_verify_phase_b_fences", fences),
            mock.patch.object(B, "_execute_target_migration_verified",
                              lambda *_a, migration, **_k: h.dba_target_apply(migration["name"])),
            mock.patch.object(B, "_bounded_acceptance", acceptance),
            mock.patch.object(B, "_write_receipt", write_receipt),
            mock.patch.object(B, "_verify_maintenance_gate_closed", lambda *_a, **_k: None),
            mock.patch.object(B, "_create_maintenance_gate",
                              lambda *_a, **_k: (pathlib.Path("/down"), 1, "9" * 64)),
            mock.patch.object(B.os, "readlink", lambda *_a, **_k: str(h.root / "releases" / m.APPLICATION_SHA)),
            mock.patch.object(B, "_lstat", lambda path, reason: m.root_lstat(path, reason)),
        ]
        return patches

    def run(self):
        with contextlib.ExitStack() as stack:
            for patch in self.patches():
                stack.enter_context(patch)
            return B.deploy_release(self.h.profile, invoking_uid=os.getuid(),
                                    application_sha=m.APPLICATION_SHA, artifact_sha256=self.archive_sha)


class DeployReleaseNoDDL(unittest.TestCase):
    def state_after(self, d, result, state, reason):
        self.assertEqual((result.status, result.reason), ("HOLD", reason), result)
        self.assertEqual(d.journal()["state"], state)

    def test_success_completes_the_journal_and_reports_database_unchanged(self):
        d = DeployHarness(self)
        result = d.run()
        self.assertEqual((result.status, result.reason), ("PASS", "release_accepted"), result)
        self.assertEqual(d.journal()["state"], "COMPLETE")
        self.assertEqual(d.calls, {"symlink": 1, "reload": 1, "remove_gate": 1})
        self.assertIs(d.receipts[0]["database_changed"], False)
        self.assertEqual(d.h.tally["backup"], 1)

    def test_the_candidate_gets_the_exact_vendor_rule_right_before_activation(self):
        d = DeployHarness(self)
        result = d.run()
        self.assertEqual((result.status, result.reason), ("PASS", "release_accepted"), result)
        self.assertIn((m.APPLICATION_SHA, {"full_tree": True}, 0), d.vendor_calls)
        self.assertEqual(d.vendor_calls[-1], (m.APPLICATION_SHA, {"full_tree": True}, 0),
                         "the last vendor check before the switch is the exact one on the candidate")

    def test_a_candidate_lock_mismatch_never_switches_the_pointer(self):
        # e.g. an 87-package marketing-only release on the 97-package vendor (2.1.42 review P1).
        d = DeployHarness(self)
        d.faults["vendor_exact"] = B.DeployRefused("composer_vendor_lock_mismatch")
        result = d.run()
        self.assertNotEqual(result.status, "PASS", result)
        self.assertEqual(d.seen.get("vendor_exact"), 1, "refused by the exact candidate check")
        self.assertEqual(d.calls["symlink"], 0)
        self.assertEqual(d.receipts, [])

    def test_a_same_sha_redeploy_is_rechecked_exactly_before_anything_else(self):
        d = DeployHarness(self)
        d.previous_sha = m.APPLICATION_SHA
        d.faults["vendor_exact"] = B.DeployRefused("composer_vendor_lock_mismatch")
        result = d.run()
        self.assertEqual((result.status, result.reason), ("HOLD", "composer_vendor_lock_mismatch"), result)
        self.assertEqual(d.vendor_calls, [("previous", {}, 0)])
        self.assertEqual(d.calls["symlink"], 0)

    def test_failure_before_activation_keeps_a_retryable_journal_and_never_switches(self):
        d = DeployHarness(self)
        d.faults["fences"] = (2, B.DeployRefused("phase_b_fence_probe_failed"))
        result = d.run()
        self.state_after(d, result, "FENCES_CLOSED", "phase_b_retryable")
        self.assertEqual(d.calls, {"symlink": 0, "reload": 0, "remove_gate": 0})

    def test_failure_after_the_pointer_switch_but_before_the_activation_record_requires_recovery(self):
        d = DeployHarness(self)
        d.faults["reload"] = B.DeployRefused("php_fpm_reload_failed")
        result = d.run()
        self.state_after(d, result, "RECOVERY_REQUIRED", "phase_b_recovery_required")
        self.assertEqual(d.calls["symlink"], 1)
        self.assertEqual(d.calls["remove_gate"], 0)

    def test_acceptance_failure_after_activation_requires_recovery_and_is_not_complete(self):
        d = DeployHarness(self)
        d.faults["acceptance"] = B.DeployRefused("post_deploy_acceptance_failed")
        result = d.run()
        self.state_after(d, result, "RECOVERY_REQUIRED", "phase_b_recovery_required")
        self.assertEqual(d.receipts, [])

    def test_cleanup_failure_after_activation_requires_recovery(self):
        d = DeployHarness(self)
        d.faults["remove_gate"] = B.DeployRefused("maintenance_gate_cleanup_failed")
        result = d.run()
        self.state_after(d, result, "RECOVERY_REQUIRED", "phase_b_recovery_required")
        self.assertEqual(d.receipts, [])

    def test_a_retryable_journal_resumes_re_restores_the_pinned_backup_and_completes(self):
        d = DeployHarness(self)
        d.faults["fences"] = (2, B.DeployRefused("phase_b_fence_probe_failed"))
        first = d.run()
        self.assertEqual(first.reason, "phase_b_retryable")
        d.faults.clear()
        d.seen.clear()
        restores_before = len(d.h.database.restores) if hasattr(d.h.database, "restores") else None
        second = d.run()
        self.assertEqual((second.status, second.reason), ("PASS", "release_accepted"), second)
        self.assertEqual(d.journal()["state"], "COMPLETE")
        self.assertEqual(d.h.tally["backup"], 1, "the pinned backup is reused, never re-taken")
        if restores_before is not None:
            self.assertGreater(len(d.h.database.restores), restores_before)

    def test_target_drift_between_attempts_is_refused_and_requires_recovery(self):
        d = DeployHarness(self)
        d.faults["fences"] = (2, B.DeployRefused("phase_b_fence_probe_failed"))
        d.run()
        d.faults.clear()
        d.seen.clear()
        d.h.database.schemas[B.DATABASE].append("2026_12_04_000000_changed_while_down")
        result = d.run()
        self.state_after(d, result, "RECOVERY_REQUIRED", "phase_b_recovery_required")
        self.assertEqual(d.calls["symlink"], 0, "a drifted target must never be activated")
        self.assertEqual(d.receipts, [])


class DeployReleaseDbaHandoff(unittest.TestCase):
    def manifest(self):
        return {"database_scope": "migrations", "database_rehearsal_required": True,
                "database_migrations": [dict(item) for item in m.RELEASE], "files_sha256": "d" * 64}

    def test_resume_without_the_dba_receipt_keeps_the_handoff_journal_resumable(self):
        d = DeployHarness(self, manifest=self.manifest(), migrations=m.RELEASE)
        first = d.run()
        self.assertEqual((first.status, first.reason), ("HOLD", "phase2b_dba_handoff_required"), first)
        self.assertEqual(d.journal()["state"], "DBA_HANDOFF_REQUIRED")
        second = d.run()
        self.assertEqual(second.status, "HOLD", second)
        self.assertEqual(d.journal()["state"], "DBA_HANDOFF_REQUIRED",
                         "a missing receipt must not destroy the resumable journal")
        self.assertEqual(second.reason, "phase2b_dba_receipt_missing_or_unprotected")
        self.assertEqual(d.calls["symlink"], 0)


class PreflightPendingRetry(unittest.TestCase):
    """preflight offers a no-DDL retry only in the exact, verified situation."""

    ACTIVE = "b" * 40

    def retryable(self):
        d = DeployHarness(self)
        d.faults["fences"] = (2, B.DeployRefused("phase_b_fence_probe_failed"))
        self.assertEqual(d.run().reason, "phase_b_retryable")
        return d

    def preflight(self, d, *, receipt=True, gate_ok=True, reconcile_error=None):
        h, root = d.h, d.h.root
        calls = {"reconcile": 0, "unreceipted": 0, "accept_http": [], "vendor_exact": []}

        def reconcile(*_a, **kwargs):
            calls["reconcile"] += 1
            calls["accept_http"].append(kwargs.get("accept_http", True))
            if reconcile_error is not None and kwargs.get("accept_http", True) is False:
                raise reconcile_error

        def unreceipted(*_a, **_k):
            calls["unreceipted"] += 1
            return SimpleNamespace(status="PASS", reason="x", receipt_sha256="e" * 64)

        def gate(*_a, **_k):
            if not gate_ok:
                raise B.DeployRefused("phase_b_maintenance_gate_invalid")

        def vendor_exact(_profile, release_dir, **kwargs):
            # 2.1.42: a receipt-less active release is re-checked with the exact vendor rule.
            calls["vendor_exact"].append((release_dir, kwargs))

        extra = [
            mock.patch.object(B, "_verify_release_vendor", vendor_exact),
            mock.patch.object(B, "_release_manifest", lambda *_a, **_k: {"artifact_sha256": "c" * 64}),
            mock.patch.object(B, "_successful_receipt",
                              lambda *_a, **_k: ({"database_changed": False}, "e" * 64) if receipt or calls["unreceipted"] else None),
            mock.patch.object(B, "_reconcile_database_success_receipt", reconcile),
            mock.patch.object(B, "_reconcile_unreceipted_active_release", unreceipted),
            mock.patch.object(B, "_verify_maintenance_gate_closed", gate),
        ]
        with contextlib.ExitStack() as stack:
            for patch in d.patches() + extra:
                stack.enter_context(patch)
            result = B.preflight(h.profile, invoking_uid=os.getuid())
        return result, calls

    def test_a_qualifying_journal_with_a_receipt_and_a_closed_gate_offers_the_retry_without_http_acceptance(self):
        d = self.retryable()
        result, calls = self.preflight(d)
        self.assertEqual(result["result"], "PASS", result)
        self.assertEqual(result["pending_retry"]["application_sha"], m.APPLICATION_SHA)
        self.assertEqual(result["application_sha"], self.ACTIVE)
        self.assertEqual(calls["accept_http"], [False],
                         "only live HTTP acceptance is skipped; the database reconciliation still runs")
        self.assertEqual(calls["vendor_exact"], [], "a receipt-backed active release is a released one")

    def test_database_drift_of_the_active_release_blocks_the_retry_offer(self):
        d = self.retryable()
        with self.assertRaises(B.DeployRefused) as caught:
            self.preflight(d, reconcile_error=B.DeployRefused("phase_b_receipt_database_state_mismatch"))
        self.assertEqual(str(caught.exception), "phase_b_receipt_database_state_mismatch")

    def test_an_unverifiable_gate_falls_back_to_the_strict_path(self):
        d = self.retryable()
        result, calls = self.preflight(d, gate_ok=False)
        self.assertEqual(result["result"], "PASS", result)
        self.assertNotIn("pending_retry", result)
        self.assertEqual(calls["accept_http"], [True], "the strict path re-checks the live site")

    def test_without_a_durable_receipt_for_the_active_release_no_retry_is_offered(self):
        d = self.retryable()
        result, calls = self.preflight(d, receipt=False)
        self.assertEqual(result["result"], "PASS")
        self.assertNotIn("pending_retry", result)
        self.assertEqual(calls["unreceipted"], 1)
        self.assertEqual(len(calls["vendor_exact"]), 1)
        self.assertEqual(calls["vendor_exact"][0][1], {}, "the receipt-less active release keeps the exact rule")

    def test_a_journal_for_another_base_release_is_not_offered(self):
        d = self.retryable()
        path = next((d.h.root / "state").glob("db-release-*.json"))
        value = json.loads(path.read_text()); value["previous_sha"] = "9" * 40
        path.write_text(json.dumps(value)); path.chmod(0o600)
        result, _calls = self.preflight(d)
        self.assertNotIn("pending_retry", result)


if __name__ == "__main__":
    unittest.main()
