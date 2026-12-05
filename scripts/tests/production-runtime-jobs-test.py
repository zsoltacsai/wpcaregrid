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
