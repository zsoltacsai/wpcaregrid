#!/usr/bin/env python3
"""Helper 2.1.29 GitHub CI evidence association tests (synthetic API only).

GitHub returns an empty ``pull_requests`` list for some valid PR-head runs. The
2.1.24 helper required that list to name the merged PR and therefore held a
real merged PR. These tests prove 2.1.29 accepts the exact case only through the
independently fetched immutable PR merge/head/base/repository and check-suite
binding, and refuses every wrong SHA, repository, base, branch, merge state or
status. The caller supplies only the application SHA.
"""
from __future__ import annotations

import importlib.util
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True

spec = importlib.util.spec_from_file_location(
    "backend_2126_ci", ROOT / "scripts/deployment_backend_v2_1_29.py")
B = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = B
spec.loader.exec_module(B)

APP = "e" * 40
HEAD = "c" * 40
BASE = "1" * 40
PR = 501
HEAD_REF = "codex/production-activation"
REPO = B.GITHUB_REPOSITORY


def repo(name=REPO):
    return {"full_name": name}


def pr_object(*, merge_commit=APP, merged_at="2026-12-03T10:00:00Z", base_ref=B.PRIMARY_BRANCH,
              base_repo=REPO, head_sha=HEAD, head_ref=HEAD_REF, head_repo=REPO, number=PR):
    return {"number": number, "merge_commit_sha": merge_commit, "merged_at": merged_at,
            "state": "closed", "merged": True,
            "base": {"ref": base_ref, "sha": BASE, "repo": repo(base_repo)},
            "head": {"sha": head_sha, "ref": head_ref, "repo": repo(head_repo)}}


def run_object(run_id, *, sha, event, branch, path=".github/workflows/ci.yml",
               repository=REPO, head_repository=REPO, status="completed",
               conclusion="success", pull_requests=None):
    return {"id": run_id, "head_sha": sha, "event": event, "head_branch": branch,
            "path": path, "status": status, "conclusion": conclusion,
            "created_at": "2026-12-03T10:00:00Z", "run_attempt": 1,
            "repository": repo(repository), "head_repository": repo(head_repository),
            "pull_requests": [] if pull_requests is None else pull_requests}


def suite_object(*, sha=HEAD, branch=HEAD_REF, repository=REPO, status="completed",
                 conclusion="success", app="github-actions", pull_requests=None):
    return {"head_sha": sha, "head_branch": branch, "repository": repo(repository),
            "status": status, "conclusion": conclusion, "app": {"slug": app},
            "pull_requests": [] if pull_requests is None else pull_requests}


def jobs_object(*, failed=None):
    jobs = []
    for name in B.REQUIRED_CI_JOBS:
        jobs.append({"name": name, "status": "completed",
                     "conclusion": "failure" if name == failed else "success"})
    return {"jobs": jobs, "total_count": len(jobs)}


class CiEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.pr_run = 46734782731
        self.push_run = 46738662401
        self.pr_suite = 7001
        self.push_suite = 7002
        self.pr_head = HEAD
        self.app = APP

    def responses(self, *, pr=None, pull_detail=None, merge_parents=(BASE, HEAD),
                  pr_run=None, push_run=None, pr_suite=None, push_suite=None,
                  pr_jobs=None, push_jobs=None):
        pr = pr or [pr_object()]
        pull_detail = pull_detail or pr_object()
        pr_run = pr_run or run_object(self.pr_run, sha=self.pr_head, event="pull_request",
                                      branch=HEAD_REF)
        push_run = push_run or run_object(self.push_run, sha=self.app, event="push",
                                          branch=B.PRIMARY_BRANCH)
        pr_suite = pr_suite or suite_object()
        push_suite = push_suite or suite_object(sha=self.app, branch=B.PRIMARY_BRANCH)
        pr_jobs = pr_jobs or jobs_object()
        push_jobs = push_jobs or jobs_object()
        runs = {
            "pull_request": {"workflow_runs": [pr_run], "total_count": 1},
            "push": {"workflow_runs": [push_run], "total_count": 1},
        }
        details = {
            self.pr_run: {**pr_run, "check_suite_id": self.pr_suite},
            self.push_run: {**push_run, "check_suite_id": self.push_suite},
        }
        suites = {self.pr_suite: pr_suite, self.push_suite: push_suite}
        jobs = {self.pr_run: pr_jobs, self.push_run: push_jobs}

        def fake(path):
            if path == f"/repos/{REPO}/commits/{self.app}/pulls?per_page=100":
                return pr
            if path == f"/repos/{REPO}/pulls/{PR}":
                return pull_detail
            if path == f"/repos/{REPO}/commits/{self.app}":
                return {"sha": self.app, "parents": [{"sha": sha} for sha in merge_parents]}
            if path.startswith(f"/repos/{REPO}/actions/runs?") and "event=pull_request" in path:
                return runs["pull_request"]
            if path.startswith(f"/repos/{REPO}/actions/runs?") and "event=push" in path:
                return runs["push"]
            if path.startswith(f"/repos/{REPO}/actions/runs/") and path.endswith("/jobs?per_page=100"):
                run_id = int(path.split("/")[-2])
                return jobs[run_id]
            if path.startswith(f"/repos/{REPO}/actions/runs/"):
                return details[int(path.rsplit("/", 1)[1])]
            if path.startswith(f"/repos/{REPO}/check-suites/"):
                return suites[int(path.rsplit("/", 1)[1])]
            if path == f"/repos/{REPO}":
                return {"owner": {"login": "owner"}}
            raise AssertionError(path)
        return fake

    def verify(self, fake, **kwargs):
        with patch.object(B, "_github_json", side_effect=fake), \
             patch.object(B, "_github_release_review_ledger", return_value=[]), \
             patch.object(B, "_verify_agent_release_reviews_v3", return_value={}), \
             patch.object(B, "_verify_review_report_artifacts"):
            B._verify_primary_ci_and_reviews(
                object.__new__(B.StagingProfile), self.app)

    def test_empty_pull_requests_accepted_via_immutable_pr_and_suite_binding(self):
        self.verify(self.responses())

    def test_explicit_pull_requests_binding_accepted(self):
        binding = [{"number": PR, "base": {"ref": B.PRIMARY_BRANCH, "repo": repo()},
                    "head": {"sha": HEAD, "repo": repo()}}]
        self.verify(self.responses(pr_run=run_object(
            self.pr_run, sha=HEAD, event="pull_request", branch=HEAD_REF,
            pull_requests=binding)))

    def test_suite_pull_requests_are_checked_when_present(self):
        suite = suite_object(pull_requests=[{"number": PR,
                                             "base": {"ref": B.PRIMARY_BRANCH, "repo": repo()}}])
        self.verify(self.responses(pr_suite=suite))

    def test_wrong_run_sha_repository_branch_or_event_refuses(self):
        cases = {
            "sha": run_object(self.pr_run, sha="f" * 40, event="pull_request", branch=HEAD_REF),
            "repo": run_object(self.pr_run, sha=HEAD, event="pull_request", branch=HEAD_REF,
                               repository="evil/repo"),
            "head_repo": run_object(self.pr_run, sha=HEAD, event="pull_request", branch=HEAD_REF,
                                    head_repository="evil/repo"),
            "branch": run_object(self.pr_run, sha=HEAD, event="pull_request", branch="other"),
            "event": run_object(self.pr_run, sha=HEAD, event="push", branch=HEAD_REF),
        }
        for name, run in cases.items():
            with self.subTest(name=name):
                with self.assertRaisesRegex(B.DeployRefused, "ci_evidence_"):
                    self.verify(self.responses(pr_run=run))

    def test_wrong_status_or_job_refuses(self):
        bad = run_object(self.pr_run, sha=HEAD, event="pull_request", branch=HEAD_REF,
                         status="in_progress", conclusion=None)
        with self.assertRaisesRegex(B.DeployRefused, "ci_evidence_failed"):
            self.verify(self.responses(pr_run=bad))
        with self.assertRaisesRegex(B.DeployRefused, "required_ci_check_failed"):
            self.verify(self.responses(pr_jobs=jobs_object(
                failed=B.REQUIRED_CI_JOBS[0])))

    def test_wrong_check_suite_binding_refuses(self):
        for suite in (suite_object(sha="f" * 40),
                      suite_object(branch="other"),
                      suite_object(repository="evil/repo"),
                      suite_object(status="in_progress"),
                      suite_object(conclusion="failure"),
                      suite_object(app="other-app")):
            with self.subTest(suite=suite):
                with self.assertRaisesRegex(B.DeployRefused, "ci_suite_binding_invalid"):
                    self.verify(self.responses(pr_suite=suite))

    def test_nonmerged_or_wrong_base_or_head_refuses(self):
        detail = pr_object()
        detail["merged"] = False
        with self.assertRaisesRegex(B.DeployRefused, "merged_pr_evidence_invalid"):
            self.verify(self.responses(pull_detail=detail))
        with self.assertRaisesRegex(B.DeployRefused, "merged_pr_base_invalid"):
            self.verify(self.responses(pr=[pr_object(base_ref="main")]))
        with self.assertRaisesRegex(B.DeployRefused, "merged_pr_evidence_invalid"):
            self.verify(self.responses(pr=[pr_object(head_repo="evil/repo")]))

    def test_wrong_merge_parents_refuse(self):
        for parents in ((BASE, "f" * 40), (BASE,), ("f" * 40, HEAD)):
            with self.subTest(parents=parents):
                with self.assertRaisesRegex(B.DeployRefused, "merged_pr_base_invalid"):
                    self.verify(self.responses(merge_parents=parents))

    def test_wrong_pr_number_in_nonempty_run_list_refuses(self):
        binding = [{"number": 999, "base": {"ref": B.PRIMARY_BRANCH, "repo": repo()},
                    "head": {"sha": HEAD, "repo": repo()}}]
        with self.assertRaisesRegex(B.DeployRefused, "ci_evidence_pr_binding_invalid"):
            self.verify(self.responses(pr_run=run_object(
                self.pr_run, sha=HEAD, event="pull_request", branch=HEAD_REF,
                pull_requests=binding)))

    def test_wrong_push_run_refuses(self):
        push = run_object(self.push_run, sha=self.app, event="push", branch="main")
        with self.assertRaisesRegex(B.DeployRefused, "ci_evidence_missing"):
            self.verify(self.responses(push_run=push))

    def test_call_signature_accepts_only_the_application_sha(self):
        import inspect
        params = inspect.signature(B._verify_primary_ci_and_reviews).parameters
        self.assertEqual(list(params), ["profile", "application_sha"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
