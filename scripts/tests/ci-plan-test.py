#!/usr/bin/env python3
"""The CI plan may skip work only on exact proof; every doubt is a full run."""
import copy
import json
import re
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import ci_plan  # noqa: E402

MERGE, BASE, HEAD, TREE, OTHER = ("a" * 40, "b" * 40, "c" * 40, "d" * 40, "e" * 40)
REPO = f"/repos/{ci_plan.REPOSITORY}"
NOW = datetime(2027, 1, 2, 12, 0, tzinfo=timezone.utc)
PUSH = {"GITHUB_EVENT_NAME": "push", "GITHUB_REPOSITORY": ci_plan.REPOSITORY,
        "GITHUB_REF": f"refs/heads/{ci_plan.PRIMARY_BRANCH}", "GITHUB_RUN_ATTEMPT": "1", "GITHUB_SHA": MERGE}
WORKFLOW = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")


def evidence():
    run = {"id": 7, "path": ci_plan.WORKFLOW, "head_sha": HEAD, "event": "pull_request", "head_branch": "topic",
           "head_repository": {"full_name": ci_plan.REPOSITORY}, "status": "completed", "conclusion": "success",
           "created_at": "2027-01-02T10:00:00Z"}
    return {
        "merge": {"parents": [{"sha": BASE}, {"sha": HEAD}], "commit": {"tree": {"sha": TREE}}},
        "head": {"parents": [{"sha": BASE}], "commit": {"tree": {"sha": TREE}}},
        "pulls": [{"merge_commit_sha": MERGE, "merged_at": "2027-01-02T11:00:00Z",
                   "base": {"ref": ci_plan.PRIMARY_BRANCH},
                   "head": {"sha": HEAD, "ref": "topic", "repo": {"full_name": ci_plan.REPOSITORY}}}],
        "compare": {"behind_by": 0},
        "runs": {"total_count": 1, "workflow_runs": [run]},
        "jobs": {"total_count": 7, "jobs": [{"name": name, "status": "completed", "conclusion": "success",
                                              "started_at": "2027-01-02T10:00:00Z"}
                                             for name in (ci_plan.PLAN_JOB, *ci_plan.REQUIRED_JOBS)]},
    }


def reader(data):
    def get(path):
        if path == f"{REPO}/commits/{MERGE}":
            return data["merge"]
        if path == f"{REPO}/commits/{HEAD}":
            return data["head"]
        if path.startswith(f"{REPO}/commits/{MERGE}/pulls"):
            return data["pulls"]
        if path == f"{REPO}/compare/{BASE}...{HEAD}":
            return data["compare"]
        if path.startswith(f"{REPO}/actions/runs?"):
            return data["runs"]
        if path.startswith(f"{REPO}/actions/runs/7/jobs"):
            return data["jobs"]
        raise AssertionError(path)
    return get


def decide(data=None, environment=None, paths=None, now=NOW):
    outputs, _ = ci_plan.plan(environment or PUSH, reader(data or evidence()), paths or (lambda: []), now)
    return outputs["reuse"] == "true", json.loads(outputs["connector_exclude"])


FULL = (False, [])


class Reuse(unittest.TestCase):
    def test_the_same_tree_with_a_green_pull_request_run_is_reused(self):
        self.assertEqual(decide(), (True, []))

    def test_any_missing_proof_is_a_full_run(self):
        def old(data): data["jobs"]["jobs"][1]["started_at"] = "2027-01-01T11:59:59Z"
        def newer_red(data):
            data["runs"]["workflow_runs"].append({**data["runs"]["workflow_runs"][0], "id": 8, "conclusion": "failure",
                                                  "created_at": "2027-01-02T10:30:00Z"})
            data["runs"]["total_count"] = 2
        changes = {
            "other tree": lambda d: d["head"]["commit"]["tree"].update(sha=OTHER),
            "not a merge": lambda d: d["merge"]["parents"].pop(),
            "other head": lambda d: d["pulls"][0]["head"].update(sha=OTHER),
            "no pull request": lambda d: d["pulls"].clear(),
            "two pull requests": lambda d: d["pulls"].append(copy.deepcopy(d["pulls"][0])),
            "not merged": lambda d: d["pulls"][0].update(merged_at=None),
            "other target": lambda d: d["pulls"][0]["base"].update(ref="main"),
            "fork": lambda d: d["pulls"][0]["head"]["repo"].update(full_name="someone/fork"),
            "deleted fork": lambda d: d["pulls"][0]["head"].update(repo=None),
            "behind the base": lambda d: d["compare"].update(behind_by=1),
            "run failed": lambda d: d["runs"]["workflow_runs"][0].update(conclusion="failure"),
            "run going": lambda d: d["runs"]["workflow_runs"][0].update(status="in_progress", conclusion=None),
            "other workflow": lambda d: d["runs"]["workflow_runs"][0].update(path=".github/workflows/other.yml"),
            "other event": lambda d: d["runs"]["workflow_runs"][0].update(event="workflow_dispatch"),
            "runs cut off": lambda d: d["runs"].update(total_count=101),
            "jobs cut off": lambda d: d["jobs"].update(total_count=101),
            "required job skipped": lambda d: d["jobs"]["jobs"][1].update(conclusion="skipped"),
            "required job missing": lambda d: (d["jobs"]["jobs"].pop(), d["jobs"].update(total_count=6)),
            "run made against another base": lambda d: d["jobs"]["jobs"][0].update(name="Plan (base topic-x)"),
            "one job older than a day": old,
            "a newer red run": newer_red,
            "malformed answer": lambda d: d["merge"].clear(),
        }
        for name, change in changes.items():
            with self.subTest(name):
                data = evidence()
                change(data)
                self.assertEqual(decide(data), FULL)

    def test_an_api_failure_is_a_full_run(self):
        def broken(_path): raise OSError("down")
        self.assertEqual(ci_plan.plan(PUSH, broken, lambda: [], NOW)[0]["reuse"], "false")

    def test_only_the_first_attempt_of_a_primary_push_can_reuse(self):
        for change in ({"GITHUB_RUN_ATTEMPT": "2"}, {"GITHUB_REF": "refs/heads/main"}, {"GITHUB_SHA": "short"},
                       {"GITHUB_REPOSITORY": "someone/fork"}, {"GITHUB_EVENT_NAME": "workflow_dispatch"},
                       {"GITHUB_EVENT_NAME": "pull_request"}):
            with self.subTest(change):
                self.assertEqual(decide(environment={**PUSH, **change}), FULL)


class ConnectorGrid(unittest.TestCase):
    PULL = {**PUSH, "GITHUB_EVENT_NAME": "pull_request", "GITHUB_BASE_REF": ci_plan.PRIMARY_BRANCH}

    def test_untouched_connector_gets_the_reduced_grid(self):
        outcome = decide(environment=self.PULL, paths=lambda: ["app/Models/User.php", "lang/hu/home.php"])
        self.assertEqual(outcome, (False, list(ci_plan.REDUCED_CONNECTOR_EXCLUDE)))

    def test_a_pull_request_to_another_branch_gets_the_full_grid(self):
        self.assertEqual(decide(environment={**self.PULL, "GITHUB_BASE_REF": "topic-x"}, paths=lambda: ["README.md"]), FULL)

    def test_anything_that_can_reach_the_package_gets_the_full_grid(self):
        for path in ("wordpress/composer.lock", "wordpress/wp-caregrid-connector/wp-caregrid-connector.php",
                     ".github/workflows/ci.yml", "composer.lock", "composer.json", "scripts/ci_plan.py",
                     "app/Connector/PackageBuilder.php", "config/connector.php", "config/compatibility.php", "scripts/check-connector-release.php"):
            with self.subTest(path):
                self.assertEqual(decide(environment=self.PULL, paths=lambda: ["README.md", path]), FULL)

    def test_an_unreadable_or_empty_diff_gets_the_full_grid(self):
        def broken(): raise OSError("no parent")
        for paths in (broken, lambda: []):
            self.assertEqual(decide(environment=self.PULL, paths=paths), FULL)

    def test_the_reduced_grid_keeps_the_required_lanes(self):
        kept = [(php, wordpress, database) for php in ("8.2", "8.3", "8.4", "8.5") for wordpress in ("6.8", "7.1")
                for database in ("mysql57", "mysql80", "mysql", "mariadb", "mariadb114")
                if not any(all({"php": php, "wordpress": wordpress, "database": database}[key] == value
                               for key, value in rule.items()) for rule in ci_plan.REDUCED_CONNECTOR_EXCLUDE)]
        self.assertEqual(kept, [("8.4", "7.1", "mysql"), ("8.4", "7.1", "mariadb")])


class Workflow(unittest.TestCase):
    def jobs(self):
        parts = re.split(r"(?m)^  ([a-z0-9_]+):\n", WORKFLOW.split("\njobs:\n", 1)[1])
        return dict(zip(parts[1::2], parts[2::2]))

    def test_every_other_job_runs_unless_reuse_is_proven(self):
        jobs = self.jobs()
        self.assertEqual(set(jobs), {"plan", "reused_checks", "production_only_confinement_ubuntu26", "quality", "server",
                                     "vendor_generations_apparmor", "php85_fpm_compat", "sqlite_regressions", "wordpress"})
        for name, body in jobs.items():
            if name in ("plan", "reused_checks"):
                continue
            # A failed plan leaves the output empty, so the job still runs.
            self.assertIn("    needs: plan\n    if: ${{ !cancelled() && needs.plan.outputs.reuse != 'true' }}\n", body, name)

    def test_reused_checks_report_exactly_the_required_names_and_only_on_a_push(self):
        body = self.jobs()["reused_checks"]
        self.assertIn("if: ${{ github.event_name == 'push' && needs.plan.outputs.reuse == 'true' }}", body)
        self.assertEqual(tuple(re.findall(r"(?m)^          - '(.+)'$", body)), ci_plan.REQUIRED_JOBS)

    def test_a_skipped_job_never_carries_a_required_name(self):
        # The release helper refuses a required name that appears twice in one run.
        for name in ci_plan.REQUIRED_JOBS:
            self.assertNotIn(f"\n    name: {name}\n", WORKFLOW)

    def test_the_plan_job_name_records_the_base_branch(self):
        self.assertIn("    name: Plan (base ${{ github.base_ref || github.ref_name }})\n", self.jobs()["plan"])

    def test_the_plan_token_only_reads(self):
        self.assertIn("    permissions:\n      contents: read\n      actions: read\n      pull-requests: read\n", self.jobs()["plan"])


if __name__ == "__main__":
    unittest.main()
