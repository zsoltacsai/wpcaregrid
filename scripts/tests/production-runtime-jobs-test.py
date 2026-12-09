#!/usr/bin/env python3
"""Production scheduler/worker artifacts: confinement stays bounded and the helper fence stays closable."""
import os, re, stat, subprocess, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RT = ROOT / "deploy/production-runtime"
PROFILE = (RT / "apparmor/wpcaregrid-php-cli-production-runtime").read_text()
SERVICE = (RT / "systemd/wpcaregrid-production-scheduler.service").read_text()
TIMER = (RT / "systemd/wpcaregrid-production-scheduler.timer").read_text()
WORKERS = (RT / "systemd/wpcaregrid-production-workers.service").read_text()
SUPERVISOR = (RT / "supervisor/wpcaregrid-production.conf").read_text()
JOBS = (RT / "bin/wpcaregrid-production-jobs").read_text()
CONTRACT = (ROOT / "scripts/deployment_environment_contract_2_1_38.py").read_text()


def rules(kind):
    return [l.strip() for l in PROFILE.splitlines() if l.strip().startswith(kind)]


class Profile(unittest.TestCase):
    def test_only_exact_runtime_executables_may_execute_and_all_inherit(self):
        allowed = [l.strip() for l in PROFILE.splitlines()
                   if re.match(r"\s*/\S+ [a-z]*x,", l)]
        self.assertEqual(sorted(allowed), sorted([
            "/usr/bin/php8.5 mrix,", "/usr/bin/mysql mrix,", "/usr/bin/mysqldump mrix,",
            "/bin/sh rix,", "/usr/bin/sh rix,", "/bin/dash rix,", "/usr/bin/dash rix,",
            "/usr/bin/setfacl rix,",
        ]))  # exact permissions: no ux/px/cx transition or wildcard executable grants

    def test_other_shells_tools_interpreters_and_environments_stay_denied(self):
        self.assertIn(
            "audit deny /{usr/,}{bin,sbin}/{bash,perl*,curl,wget,nc,ncat,socat,env,id,php,php8.[0-46-9],php-fpm*} x,",
            PROFILE,
        )
        self.assertIn("audit deny /usr/bin/python3{,.[0-9]*} x,", PROFILE)
        executable_denies = rules("audit deny /{usr/,}{bin,sbin}/")
        self.assertEqual(len(executable_denies), 1)
        denied_names = executable_denies[0].split("{bin,sbin}/{", 1)[1].split("}", 1)[0].split(",")
        self.assertNotIn("sh", denied_names)
        self.assertNotIn("dash", denied_names)
        for needle in ("/var/www/wpcaregrid-staging-new", "/var/lib/wpcaregrid-deploy/*/state", "/run/mysqld"):
            self.assertTrue(any("deny" in l and needle in l for l in PROFILE.splitlines()), needle)
        self.assertIn("abstractions/wpcaregrid-php-fpm-common", PROFILE)  # carries the /etc/wpcaregrid-deploy and /home denies

    def test_the_release_tree_env_and_vendor_are_read_only_and_only_storage_and_tmp_write(self):
        writable = [l for l in PROFILE.splitlines()
                    if re.match(r"\s*/\S+ .*w.*,", l) and "deny" not in l and "mrix" not in l]
        self.assertEqual(sorted(l.split()[0] for l in writable),
                         ["/tmp/{,**}", "/var/lib/wpcaregrid-deploy/production/shared/storage/{,**}"])

    def test_it_is_not_one_of_the_pinned_confinement_profiles(self):
        self.assertNotIn("wpcaregrid-php-cli-production-runtime", CONTRACT)


class Units(unittest.TestCase):
    def test_scheduler_runs_under_the_runtime_profile_and_honours_the_pause_marker(self):
        self.assertIn("AppArmorProfile=wpcaregrid-php-cli-production-runtime", SERVICE)
        self.assertIn("ConditionPathExists=!/var/lib/wpcaregrid-deploy/production/state/scheduler-paused", SERVICE)
        self.assertIn("User=www-data", SERVICE)
        self.assertIn("NoNewPrivileges=yes", SERVICE)
        self.assertIn("schedule:run", SERVICE)
        self.assertNotIn("[Install]", SERVICE)
        self.assertIn("WantedBy=timers.target", TIMER)

    def test_the_boot_start_of_workers_is_blocked_by_the_fence_marker(self):
        self.assertIn("ConditionPathExists=!/var/lib/wpcaregrid-deploy/production/state/workers-disabled", WORKERS)

    def test_every_supervisor_start_or_restart_pulls_the_workers_unit_in_again(self):
        # 2026-12-09: needrestart restarted supervisor.service; the autostart=false workers stayed down 9.5 h
        # because this unit was only wanted by multi-user.target.
        install = WORKERS.split("[Install]", 1)[1]
        wanted = [l.split("=", 1)[1].split() for l in install.splitlines() if l.startswith("WantedBy=")]
        self.assertEqual(wanted, [["multi-user.target", "supervisor.service"]])
        unit = WORKERS.split("[Service]", 1)[0]
        self.assertIn("\nAfter=supervisor.service\n", unit)
        self.assertIn("\nRequires=supervisor.service\n", unit)
        service = WORKERS.split("[Service]", 1)[1].split("[Install]", 1)[0]
        self.assertIn("\nType=oneshot\n", service)
        self.assertIn("\nRemainAfterExit=no\n", service)  # inactive afterwards, so the next restart starts it again
        self.assertEqual(re.findall(r"^TimeoutStartSec=(\S+)$", service, re.M), ["90"])
        self.assertIn("\nExecStart=/usr/local/sbin/wpcaregrid-production-jobs boot\n", service)

    def test_workers_never_use_the_deploy_profile_and_never_autostart(self):
        programs = re.findall(r"\[program:(wpcaregrid-production-[a-z]+)\]", SUPERVISOR)
        self.assertEqual(programs, ["wpcaregrid-production-default", "wpcaregrid-production-backups"])
        self.assertEqual(SUPERVISOR.count("\nautostart=false\n"), 2)
        self.assertEqual(SUPERVISOR.count("-p wpcaregrid-php-cli-production-runtime --"), 2)
        self.assertNotIn("production-deploy", SUPERVISOR.replace("; ", ""))


class Fence(unittest.TestCase):
    def test_marker_bytes_match_the_helper(self):
        for kind, text in (("worker_fence_marker", "schema=1;profile=production;workers=disabled"),
                           ("scheduler_fence_marker", "schema=1;profile=production;scheduler=paused")):
            self.assertIn(f'return b"{text}\\n"', CONTRACT)
            self.assertIn(f"'{text}'", JOBS)

    def test_close_masks_both_units_and_verifies_before_returning(self):
        self.assertIn('systemctl mask "$TIMER" "$SERVICE"', JOBS)
        self.assertIn("verify_closed", JOBS)
        self.assertIn("flock -n 9", JOBS)
        self.assertIn("flock 8", JOBS)
        self.assertIn("MAINTENANCE", JOBS)

    def test_script_is_valid_bash(self):
        subprocess.run(["bash", "-n", str(RT / "bin/wpcaregrid-production-jobs")], check=True)


FAKE_SUPERVISORCTL = r"""#!/bin/bash
# Fake supervisorctl: state files in $FAKE_DIR; 'notready' holds how many status calls fail before the socket answers.
d=$FAKE_DIR
echo "$*" >>"$d/calls"
case $1 in
    status)
        n=$(cat "$d/notready" 2>/dev/null || echo 0)
        if (( n != 0 )); then
            (( n > 0 )) && echo $((n - 1)) >"$d/notready"
            echo 'unix:///var/run/supervisor.sock no such file'; exit 4
        fi
        st=$(cat "$d/state.$2" 2>/dev/null || echo STOPPED)
        printf '%-40s %s\n' "$2" "$st"; [[ $st == RUNNING ]] || exit 3 ;;
    start)
        if [[ -e $d/fail.$2 ]]; then echo FATAL >"$d/state.$2"; echo "$2: ERROR (spawn error)"; exit 7; fi
        echo RUNNING >"$d/state.$2"; echo "$2: started" ;;
    *) exit 9 ;;
esac
"""


class Boot(unittest.TestCase):
    """Runs the real script's boot path against a fake supervisorctl (no root, no host state)."""

    PROGRAMS = ("wpcaregrid-production-default", "wpcaregrid-production-backups")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.state, self.fake, self.bin = base / "state", base / "fake", base / "bin"
        for d in (self.state, self.fake, self.bin):
            d.mkdir()
        script = JOBS.replace("readonly STATE=/var/lib/wpcaregrid-deploy/production/state",
                              f"readonly STATE={self.state}", 1)
        script = script.replace("[[ $EUID -eq 0 ]] || { echo 'must run as root' >&2; exit 2; }\n", "", 1)
        self.assertNotEqual(script, JOBS)
        self.script = base / "jobs"
        for path, text in ((self.script, script), (self.bin / "supervisorctl", FAKE_SUPERVISORCTL),
                           (self.bin / "sleep", '#!/bin/bash\necho "$*" >>"$FAKE_DIR/sleeps"\n')):
            path.write_text(text)
            path.chmod(path.stat().st_mode | stat.S_IXUSR)

    def tearDown(self):
        self.tmp.cleanup()

    def boot(self):
        env = dict(os.environ, PATH=f"{self.bin}:{os.environ['PATH']}", FAKE_DIR=str(self.fake))
        return subprocess.run(["bash", str(self.script), "boot"], env=env, capture_output=True, text=True, timeout=60)

    def calls(self, name="calls"):
        path = self.fake / name
        return path.read_text().splitlines() if path.exists() else []

    def states(self):
        return [(self.fake / f"state.{p}").read_text().strip() if (self.fake / f"state.{p}").exists() else "STOPPED"
                for p in self.PROGRAMS]

    def test_waits_for_supervisord_then_starts_and_verifies_both_workers(self):
        (self.fake / "notready").write_text("3")
        result = self.boot()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.states(), ["RUNNING", "RUNNING"])
        self.assertEqual(len(self.calls("sleeps")), 3)
        calls = self.calls()
        self.assertEqual(calls[:4], [f"status {self.PROGRAMS[0]}"] * 4)  # three refused, the fourth answers
        self.assertEqual([c for c in calls if c.startswith("start")], [f"start {p}" for p in self.PROGRAMS])
        self.assertEqual(calls[-2:], [f"status {p}" for p in self.PROGRAMS])  # verified after starting
        self.assertIn("workers RUNNING", result.stdout)

    def test_already_running_workers_are_accepted(self):
        for p in self.PROGRAMS:
            (self.fake / f"state.{p}").write_text("RUNNING")
        result = self.boot()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_the_fence_marker_starts_nothing_and_succeeds(self):
        (self.state / "workers-disabled").write_text("schema=1;profile=production;workers=disabled\n")
        result = self.boot()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls(), [])
        self.assertEqual(self.states(), ["STOPPED", "STOPPED"])

    def test_a_worker_that_does_not_reach_running_fails_the_unit(self):
        (self.fake / f"fail.{self.PROGRAMS[1]}").write_text("")
        result = self.boot()
        self.assertEqual(result.returncode, 5)
        self.assertIn(f"BOOT FAILED: {self.PROGRAMS[1]} is FATAL, not RUNNING", result.stderr)
        self.assertNotIn(self.PROGRAMS[0], result.stderr)
        self.assertNotIn("workers RUNNING", result.stdout)

    def test_supervisord_that_never_answers_fails_within_the_bound_without_starting(self):
        (self.fake / "notready").write_text("-1")  # never answers
        result = self.boot()
        self.assertEqual(result.returncode, 5)
        self.assertIn("BOOT FAILED: supervisord did not answer", result.stderr)
        self.assertEqual(len(self.calls("sleeps")), 30)
        self.assertEqual([c for c in self.calls() if not c.startswith("status")], [])

    def test_boot_still_serialises_on_jobs_lock(self):
        self.boot()
        self.assertTrue((self.state / "jobs.lock").exists())
        self.assertIn("close|open|boot)\n        exec 8>\"$STATE/jobs.lock\"\n        flock 8", JOBS)


if __name__ == "__main__":
    unittest.main()
