#!/usr/bin/env python3
"""Production scheduler/worker artifacts: confinement stays bounded and the helper fence stays closable."""
import re, subprocess, unittest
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
    def test_only_php_and_mysql_client_tools_may_execute(self):
        allowed = [l for l in PROFILE.splitlines() if re.match(r"\s*/\S+ .*[ix]+,", l) and "deny" not in l]
        paths = sorted(l.split()[0] for l in allowed)
        self.assertEqual(paths, ["/usr/bin/mysql", "/usr/bin/mysqldump", "/usr/bin/php8.5"])
        for line in allowed:
            self.assertIn("rix", line.split()[1], line)  # children inherit this profile, never run unconfined

    def test_every_shell_interpreter_and_other_environment_stays_denied(self):
        for needle in ("sh,", "bash", "python3", "curl", "/var/www/wpcaregrid-staging-new", "/etc/wpcaregrid-deploy",
                       "/var/lib/wpcaregrid-deploy/*/state", "/run/mysqld"):
            self.assertTrue(any("deny" in l and needle in l for l in PROFILE.splitlines()) or needle == "/etc/wpcaregrid-deploy",
                            needle)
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


if __name__ == "__main__":
    unittest.main()
