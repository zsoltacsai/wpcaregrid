#!/usr/bin/env python3
import json, os, sys, tempfile, unittest, fcntl
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import wpcaregrid_release_retention as r


def sha(i):
    return f"{i:040x}"


class Fixture:
    def __init__(self, n=9, live=None):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.root, self.www = base / "root", base / "www"
        for d in ("inbox", "incoming", "receipts", "state"):
            (self.root / d).mkdir(parents=True)
        (self.www / "releases").mkdir(parents=True)
        (self.root / "state" / "deploy.lock").write_text("")
        (self.root / "state" / "jobs.lock").write_text("")
        for i in range(1, n + 1):
            (self.www / "releases" / sha(i)).mkdir()
            ((self.www / "releases" / sha(i)) / "f").write_text("x" * 10)
            for d in ("inbox", "incoming"):
                (self.root / d / f"{sha(i)}.tar").write_text("t" * 5)
            rec = {"result": "PASS", "application_sha": sha(i), "previous_sha": sha(i - 1) if i > 1 else None,
                   "completed_at": f"2026-12-{i:02d}T00:00:00+00:00"}
            (self.root / "receipts" / f"deploy-{i:020d}-aaaaaaaaaaaa.json").write_text(json.dumps(rec))
        os.symlink(self.www / "releases" / sha(live or n), self.www / "current")
        self.paths = r.layout(self.root, self.www)

    def argv(self, *extra):
        return ["--root", str(self.root), "--www", str(self.www), *extra]


class Tests(unittest.TestCase):
    def test_dry_run_deletes_nothing_and_keeps_newest_five(self):
        f = Fixture()
        p = r.plan(f.paths, 5)
        self.assertEqual(p["remove_releases"], [sha(i) for i in (1, 2, 3, 4)])
        self.assertEqual(len(p["remove_tars"]), 8)
        self.assertEqual(r.main(f.argv()), 0)
        self.assertTrue((f.www / "releases" / sha(1)).exists())

    def test_apply_needs_matching_hash(self):
        f = Fixture()
        self.assertEqual(r.main(f.argv("--apply", "0" * 64, "--audit-log", str(f.root / "audit.log"))), 2)
        self.assertFalse((f.root / "audit.log").exists())
        self.assertTrue((f.www / "releases" / sha(1)).exists())
        h = r.plan(f.paths, 5)["plan_sha256"]
        self.assertEqual(r.main(f.argv("--apply", h, "--audit-log", str(f.root / "audit.log"))), 0)
        lines = [json.loads(l) for l in (f.root / "audit.log").read_text().splitlines()]
        self.assertEqual(len([l for l in lines if l["event"] == "removing"]), 12)
        self.assertEqual(len([l for l in lines if l["event"] == "removed"]), 12)
        self.assertTrue(all(len(l["sha"]) == 40 for l in lines if l["event"] == "removed"))
        self.assertEqual(lines[-1]["event"], "summary")
        self.assertEqual(lines[-1]["removed"], 12)
        self.assertFalse((f.www / "releases" / sha(1)).exists())
        self.assertFalse((f.root / "inbox" / f"{sha(1)}.tar").exists())
        self.assertTrue((f.www / "releases" / sha(9)).exists())

    def test_live_and_previous_survive_even_if_old(self):
        f = Fixture(live=2)
        p = r.plan(f.paths, 5)
        self.assertNotIn(sha(2), p["remove_releases"])
        self.assertNotIn(sha(1), p["remove_releases"])

    def test_release_without_receipt_is_kept(self):
        f = Fixture()
        (f.www / "releases" / sha(99)).mkdir()
        (f.root / "inbox" / f"{sha(98)}.tar").write_text("t")
        p = r.plan(f.paths, 5)
        self.assertNotIn(sha(99), p["remove_releases"])
        self.assertNotIn("inbox/" + f"{sha(98)}.tar", p["remove_tars"])

    def test_other_names_never_touched(self):
        f = Fixture()
        for n in (".vendor-generations", "retired", "notasha"):
            (f.www / "releases" / n).mkdir()
        (f.root / "inbox" / "keep.txt").write_text("x")
        p = r.plan(f.paths, 5)
        self.assertEqual(set(p["remove_releases"]), {sha(i) for i in (1, 2, 3, 4)})
        self.assertFalse(any("keep.txt" in t for t in p["remove_tars"]))

    def test_fence_lock_and_bad_receipt_refuse(self):
        f = Fixture()
        (f.root / "state" / "workers-disabled").write_text("")
        with self.assertRaises(r.Refused):
            r.plan(f.paths, 5)
        (f.root / "state" / "workers-disabled").unlink()
        fd = os.open(f.root / "state" / "deploy.lock", os.O_RDWR)
        fcntl.flock(fd, fcntl.LOCK_EX)
        self.assertEqual(r.main(f.argv()), 2)
        os.close(fd)
        (f.root / "receipts" / "deploy-bad.json").write_text("{not json")
        with self.assertRaises(r.Refused):
            r.plan(f.paths, 5)

    def test_keep_floor_and_missing_live_receipt(self):
        f = Fixture()
        with self.assertRaises(r.Refused):
            r.plan(f.paths, 2)
        os.remove(f.www / "current")
        os.symlink(f.www / "releases" / sha(99), f.www / "current")
        with self.assertRaises(r.Refused):
            r.plan(f.paths, 5)

    def test_symlinked_release_dir_is_not_followed(self):
        f = Fixture()
        outside = Path(f.tmp.name) / "outside"
        outside.mkdir()
        (outside / "x").write_text("x")
        os.rename(f.www / "releases" / sha(1), Path(f.tmp.name) / "moved")
        os.symlink(outside, f.www / "releases" / sha(1))
        p = r.plan(f.paths, 5)
        self.assertNotIn(sha(1), p["remove_releases"])


class HardeningTests(unittest.TestCase):
    def test_symlinked_root_refuses(self):
        f = Fixture()
        other = Path(f.tmp.name) / "other"
        other.mkdir()
        os.rename(f.www / "releases", Path(f.tmp.name) / "real-releases")
        os.symlink(other, f.www / "releases")
        with self.assertRaises(r.Refused):
            r.plan(f.paths, 5)

    def test_open_journal_and_markers_refuse(self):
        for name, body in (("db-release-abc.json", '{"state":"MIGRATING"}'), ("bootstrap-install.json", '{"state":"RECOVERY_REQUIRED"}'), ("db-release-bad.json", "{x"),
                           (".db-release-tmp", ""), ("phase2b-rehearsal-1.json", "{}"), ("maintenance", "other"), ("phase2b-rehearsal-1.json", '{"state":"RUNNING"}'),
                           ("phase2b-rehearsal-2.json", '{"state":"CLEANED","cleanup_verified":false}'),
                           ("phase2b-restore-definer-1.json", "{}"),
                           ("surprise.txt", "")):
            f = Fixture()
            (f.root / "state" / name).write_text(body)
            with self.assertRaises(r.Refused, msg=name):
                r.plan(f.paths, 5)

    def test_known_idle_production_state_files_are_fine(self):
        f = Fixture()
        st = f.root / "state"
        (st / "jobs.lock").write_text("")
        (st / "maintenance").write_text("WPCG-FIXTURE-CANARY-v1\n")
        (st / "phase2b-rehearsal-abc.json").write_text('{"state":"CLEANED","cleanup_verified":true}')
        (st / "phase2b-dba-receipt-abc.json").write_text('{"schema":1}')
        self.assertEqual(len(r.plan(f.paths, 5)["remove_releases"]), 4)

    def test_completed_journal_is_fine(self):
        f = Fixture()
        (f.root / "state" / "db-release-abc.json").write_text('{"state":"COMPLETE"}')
        (f.root / "state" / "bootstrap-install.json").write_text('{"state":"COMPLETE"}')
        self.assertEqual(len(r.plan(f.paths, 5)["remove_releases"]), 4)

    def test_object_swapped_after_plan_refuses(self):
        f = Fixture()
        p = r.plan(f.paths, 5)
        victim = f.www / "releases" / sha(1)
        import shutil
        shutil.rmtree(victim)
        victim.mkdir()
        with self.assertRaises(r.Refused):
            r.apply(f.paths, p)
        self.assertTrue(f.www.joinpath("releases", sha(2)).exists())

    def test_plan_hash_changes_with_object_identity(self):
        f = Fixture()
        h1 = r.plan(f.paths, 5)["plan_sha256"]
        import shutil
        shutil.rmtree(f.www / "releases" / sha(1))
        (f.www / "releases" / sha(1)).mkdir()
        self.assertNotEqual(h1, r.plan(f.paths, 5)["plan_sha256"])


class AuditFailureTest(unittest.TestCase):
    def test_audit_failure_stops_before_any_deletion(self):
        f = Fixture()
        p = r.plan(f.paths, 5)
        fd = os.open(f.root / "ro.log", os.O_RDONLY | os.O_CREAT, 0o600)  # writes fail with EBADF
        try:
            with self.assertRaises(OSError):
                r.apply(f.paths, p, fd)
        finally:
            os.close(fd)
        self.assertTrue((f.www / "releases" / sha(1)).exists())


class ReceiptAndJobsLockTest(unittest.TestCase):
    def test_orphan_dba_receipt_refuses(self):
        f = Fixture()
        (f.root / "state" / "phase2b-dba-receipt-abc.json").write_text('{"schema":1}')
        with self.assertRaises(r.Refused):
            r.plan(f.paths, 5)
        (f.root / "state" / "phase2b-rehearsal-abc.json").write_text('{"state":"RUNNING"}')
        with self.assertRaises(r.Refused):
            r.plan(f.paths, 5)
        (f.root / "state" / "phase2b-rehearsal-abc.json").write_text('{"state":"CLEANED","cleanup_verified":true}')
        self.assertEqual(len(r.plan(f.paths, 5)["remove_releases"]), 4)

    def test_busy_jobs_lock_refuses(self):
        f = Fixture()
        fd = os.open(f.root / "state" / "jobs.lock", os.O_RDONLY)
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            self.assertEqual(r.main(f.argv()), 2)
        finally:
            os.close(fd)
        self.assertEqual(r.main(f.argv()), 0)


class JournalFileTypeTest(unittest.TestCase):
    def test_symlinked_journal_refuses(self):
        f = Fixture()
        ext = Path(f.tmp.name) / "ext.json"
        ext.write_text('{"state":"COMPLETE"}')
        os.symlink(ext, f.root / "state" / "bootstrap-install.json")
        with self.assertRaises(r.Refused):
            r.plan(f.paths, 5)

    def test_non_regular_audit_log_refuses_before_deletion(self):
        f = Fixture()
        h = r.plan(f.paths, 5)["plan_sha256"]
        fifo = f.root / "audit.fifo"
        os.mkfifo(fifo)
        self.assertEqual(r.main(f.argv("--apply", h, "--audit-log", str(fifo))), 2)
        self.assertTrue((f.www / "releases" / sha(1)).exists())

    def test_removed_record_failure_reports_partial_audit(self):
        f = Fixture()
        p = r.plan(f.paths, 5)
        calls = {"n": 0}
        real = r._audit

        def flaky(fd, rec):
            if rec["event"] == "removed":
                raise OSError("disk full")
            real(fd, rec)

        r._audit = flaky
        try:
            fd = os.open(f.root / "a.log", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            out = r.apply(f.paths, p, fd)
            os.close(fd)
        finally:
            r._audit = real
        self.assertEqual(len(out["removed"]), 12)
        self.assertEqual(len(out["audit_incomplete"]), 12)


class ShortWriteTest(unittest.TestCase):
    def test_short_writes_are_completed(self):
        f = Fixture()
        path = f.root / "a.log"
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        real = os.write
        os.write = lambda d, b: real(d, bytes(b)[:3])
        try:
            r._audit(fd, {"event": "removing", "path": "x"})
        finally:
            os.write = real
            os.close(fd)
        rec = json.loads(path.read_text())
        self.assertEqual(rec["event"], "removing")

    def test_zero_progress_write_raises(self):
        f = Fixture()
        fd = os.open(f.root / "a.log", os.O_WRONLY | os.O_CREAT, 0o600)
        real = os.write
        os.write = lambda d, b: 0
        try:
            with self.assertRaises(OSError):
                r._audit(fd, {"event": "x"})
        finally:
            os.write = real
            os.close(fd)


if __name__ == "__main__":
    unittest.main()
