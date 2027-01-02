#!/usr/bin/env python3
"""Deterministic, offline tests for exact merged-primary CI authorization."""

import importlib.util
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/verify-release-ci.py"
spec = importlib.util.spec_from_file_location("release_ci", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
admission_spec = importlib.util.spec_from_file_location(
    "release_admission_v3_for_ci_test", ROOT / "scripts/release_admission_v3.py"
)
admission = importlib.util.module_from_spec(admission_spec)
admission_spec.loader.exec_module(admission)

SHA = "a" * 40
EXPECTED_REQUIRED_JOBS = (
    "Quality (lint, style, dependencies, build, secrets)",
    "Connector tests in WordPress (PHP 8.4, sqlite)",
    "Connector tests in WordPress (PHP 8.4, mysql)",
    "Connector tests in WordPress (PHP 8.4, mariadb)",
    "Server tests (PHP 8.5, mysql)",
    "Server SQLite regression gate (PHP 8.5)",
)
EXPECTED_MYSQL_SERVER_JOBS = (
    "Server tests (PHP 8.5, mysql)",
)
RUN = {
    "id": 123456,
    "head_sha": SHA,
    "head_branch": module.BRANCH,
    "event": "push",
    "path": module.WORKFLOW,
    "status": "completed",
    "conclusion": "success",
    "created_at": "2026-10-17T10:00:00Z",
}


def good_jobs():
    jobs = [
        {"name": name, "status": "completed", "conclusion": "success", "steps": []}
        for name in module.REQUIRED_JOBS
    ]
    for name in module.MYSQL_SERVER_JOBS:
        mysql = next(job for job in jobs if job["name"] == name)
        mysql["steps"] = [{"name": module.MYSQL_GATE, "status": "completed", "conclusion": "success"}]
    return jobs


def run_case(run, jobs):
    responses = iter(({"total_count": 1, "workflow_runs": [run]}, {"total_count": len(jobs), "jobs": jobs}))
    module.api_json = lambda _url: next(responses)
    return module.verify_release(SHA)


def rejected(run, jobs):
    try:
        run_case(run, jobs)
    except module.EvidenceError:
        return
    raise AssertionError("unsafe release evidence was accepted")


def main():
    assert module.REQUIRED_JOBS == EXPECTED_REQUIRED_JOBS
    assert module.MYSQL_SERVER_JOBS == EXPECTED_MYSQL_SERVER_JOBS
    assert module.REQUIRED_JOBS == admission.REQUIRED_CI_JOBS
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "name: Server tests (PHP ${{ matrix.php }}, mysql)" in workflow
    assert "php: ['8.5']" in workflow
    assert "name: ${{ needs.plan.outputs.reuse == 'true' && 'Not run again' || 'Server SQLite regression gate (PHP 8.5)' }}" in workflow
    assert "name: Server tests (PHP 8.4, mysql)" not in workflow
    assert "name: Server SQLite regression gate (PHP 8.4)" not in workflow
    for name in module.REQUIRED_JOBS[1:4]:
        assert name in workflow
    assert "Server tests (PHP 8.4, mysql)" not in workflow
    assert "Server SQLite regression gate (PHP 8.4)" not in workflow

    result = run_case(RUN.copy(), good_jobs())
    assert result == {"target_sha": SHA, "workflow_run_id": 123456, "mandatory_checks": 6}

    rejected({**RUN, "status": "in_progress", "conclusion": None}, good_jobs())
    rejected({**RUN, "conclusion": "cancelled"}, good_jobs())
    rejected({**RUN, "event": "pull_request"}, good_jobs())
    rejected({**RUN, "head_sha": "b" * 40}, good_jobs())
    rejected({**RUN, "path": ".github/workflows/other.yml"}, good_jobs())
    rejected(RUN.copy(), good_jobs()[:-1])
    failed = good_jobs()
    failed[0]["conclusion"] = "failure"
    rejected(RUN.copy(), failed)
    skipped = good_jobs()
    skipped[0]["status"] = "completed"
    skipped[0]["conclusion"] = "skipped"
    rejected(RUN.copy(), skipped)
    duplicate = good_jobs()
    duplicate.append(duplicate[0].copy())
    rejected(RUN.copy(), duplicate)

    for mysql_name in module.MYSQL_SERVER_JOBS:
        no_gate = good_jobs()
        next(job for job in no_gate if job["name"] == mysql_name)["steps"] = []
        rejected(RUN.copy(), no_gate)

        duplicate_gate = good_jobs()
        duplicate_gate_job = next(job for job in duplicate_gate if job["name"] == mysql_name)
        duplicate_gate_job["steps"].append(duplicate_gate_job["steps"][0].copy())
        rejected(RUN.copy(), duplicate_gate)

        failed_gate = good_jobs()
        next(job for job in failed_gate if job["name"] == mysql_name)["steps"][0]["conclusion"] = "failure"
        rejected(RUN.copy(), failed_gate)

        skipped_gate = good_jobs()
        next(job for job in skipped_gate if job["name"] == mysql_name)["steps"][0]["conclusion"] = "skipped"
        rejected(RUN.copy(), skipped_gate)

        incomplete_gate = good_jobs()
        next(job for job in incomplete_gate if job["name"] == mysql_name)["steps"][0]["status"] = "in_progress"
        rejected(RUN.copy(), incomplete_gate)

    missing_jobs = good_jobs()
    missing_jobs = [job for job in missing_jobs if job["name"] != "Server SQLite regression gate (PHP 8.5)"]
    rejected(RUN.copy(), missing_jobs)
    unexpected_job_name = good_jobs()
    next(job for job in unexpected_job_name if job["name"] == "Server tests (PHP 8.5, mysql)")["name"] = "Server tests (PHP 8.5, mariadb)"
    rejected(RUN.copy(), unexpected_job_name)

    # GitHub reports a seventh matrix-expanded job but returns only six; reject the incomplete page.
    responses = iter(({"total_count": 21, "workflow_runs": [RUN]}, {"total_count": 7, "jobs": good_jobs()}))
    module.api_json = lambda _url: next(responses)
    try:
        module.verify_release(SHA)
    except module.EvidenceError:
        pass
    else:
        raise AssertionError("incomplete workflow-run pagination was accepted")

    responses = iter(({"total_count": 1, "workflow_runs": [RUN]}, {"total_count": 101, "jobs": good_jobs()}))
    module.api_json = lambda _url: next(responses)
    try:
        module.verify_release(SHA)
    except module.EvidenceError:
        pass
    else:
        raise AssertionError("incomplete mandatory-job pagination was accepted")

    for invalid in ("", "a" * 39, "g" * 40, "-" + "a" * 39):
        try:
            module.verify_release(invalid)
        except module.EvidenceError:
            continue
        raise AssertionError("invalid SHA was accepted")

    controller = (ROOT / "scripts/deploy-staging.sh").read_text(encoding="utf-8")
    assert "/usr/bin/env -i PATH=" in controller
    assert "/usr/bin/python3 \"${CONTROLLER_DIR}/verify-release-ci.py\" \"$TARGET_SHA\"" in controller
    assert "GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL='/dev/null'" in controller
    assert "target_commit\" == \"$fetched_tip" in controller
    print("Exact-SHA release CI policy fixtures passed.")


if __name__ == "__main__":
    main()
