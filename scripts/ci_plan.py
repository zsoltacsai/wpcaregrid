#!/usr/bin/env python3
"""Decide what one CI run has to do, so runners do not repeat finished work.

Two outputs, both written to GITHUB_OUTPUT:

reuse              "true" only for the push of a pull request merge whose tree is
                   byte for byte the tree that pull request's own CI already
                   passed. Every required job then reports that earlier result.
connector_exclude  JSON list for the Connector matrix. Empty means the full grid.

Every doubt ends in the full run: an API error, an unexpected answer, an unknown
event or an unreadable diff never skips anything. A re-run of a push run
(attempt 2 or later) is always a full run.
"""
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

REPOSITORY = "zsoltacsai/wpcaregrid"
PRIMARY_BRANCH = "claude/ecstatic-wozniak-oemyuf"
WORKFLOW = ".github/workflows/ci.yml"
REQUIRED_JOBS = (
    "Quality (lint, style, dependencies, build, secrets)",
    "Connector tests in WordPress (PHP 8.4, sqlite)",
    "Connector tests in WordPress (PHP 8.4, mysql)",
    "Connector tests in WordPress (PHP 8.4, mariadb)",
    "Server tests (PHP 8.5, mysql)",
    "Server SQLite regression gate (PHP 8.5)",
)
# The advisory checks depend on the day, not only on the tree.
MAX_AGE = timedelta(hours=24)
# The Plan job's own name records the base branch a run was made against. Changing a
# pull request's base starts no new run, so an earlier result may cover another tree.
PLAN_JOB = f"Plan (base {PRIMARY_BRANCH})"
SHA_RE = re.compile(r"[0-9a-f]{40}\Z")

# Leaves PHP 8.4 / WordPress 7.1 on MySQL 8.4 and MariaDB 10.11 in the grid. The
# workflow's include list adds SQLite and the WordPress 7.2 lanes, so all three
# required Connector checks always run.
REDUCED_CONNECTOR_EXCLUDE = (
    {"php": "8.2"}, {"php": "8.3"}, {"php": "8.5"}, {"wordpress": "6.8"},
    {"database": "mysql57"}, {"database": "mysql80"}, {"database": "mariadb114"},
)
# The package is built by the application, so its dependencies count as well.
CONNECTOR_PREFIXES = ("wordpress/", ".github/")
CONNECTOR_FILES = ("composer.json", "composer.lock", "config/compatibility.php", "scripts/ci_plan.py")


class NotProven(Exception):
    """The earlier run cannot stand in for this one; run everything."""


def require(condition, reason):
    if not condition:
        raise NotProven(reason)


def github_get(path):
    request = urllib.request.Request(
        "https://api.github.com" + path,
        headers={"Accept": "application/vnd.github+json",
                 "Authorization": "Bearer " + os.environ["GH_TOKEN"],
                 "X-GitHub-Api-Version": "2022-11-28"})
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)


def timestamp(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def proven_head(sha, get, now):
    """Return the pull request head whose green run covers exactly this tree."""
    require(SHA_RE.match(sha), "commit_invalid")
    repo = f"/repos/{REPOSITORY}"
    commit = get(f"{repo}/commits/{sha}")
    parents = [parent["sha"] for parent in commit["parents"]]
    require(len(parents) == 2, "not_a_merge_commit")
    base, head = parents

    pulls = [pull for pull in get(f"{repo}/commits/{sha}/pulls?per_page=100")
             if pull["merge_commit_sha"] == sha and pull["merged_at"]]
    require(len(pulls) == 1, "merged_pull_request_not_unique")
    pull = pulls[0]
    require(pull["base"]["ref"] == PRIMARY_BRANCH and pull["head"]["sha"] == head
            and pull["head"]["repo"]["full_name"] == REPOSITORY, "pull_request_mismatch")

    head_tree = get(f"{repo}/commits/{head}")["commit"]["tree"]["sha"]
    require(SHA_RE.match(head_tree) and head_tree == commit["commit"]["tree"]["sha"], "tree_differs")
    # With the base inside the head, the merge ref the run tested is the head's own tree.
    require(get(f"{repo}/compare/{base}...{head}")["behind_by"] == 0, "head_was_behind_base")

    query = urllib.parse.urlencode({"head_sha": head, "event": "pull_request", "per_page": 100})
    answer = get(f"{repo}/actions/runs?{query}")
    require(answer["total_count"] == len(answer["workflow_runs"]), "runs_incomplete")
    runs = [run for run in answer["workflow_runs"]
            if run["path"] == WORKFLOW and run["head_sha"] == head and run["event"] == "pull_request"
            and run["head_branch"] == pull["head"]["ref"]
            and run["head_repository"]["full_name"] == REPOSITORY]
    require(runs, "pull_request_run_missing")
    run = max(runs, key=lambda item: (item["created_at"], item["id"]))
    require(run["status"] == "completed" and run["conclusion"] == "success", "pull_request_run_not_green")

    answer = get(f"{repo}/actions/runs/{run['id']}/jobs?per_page=100")
    require(answer["total_count"] == len(answer["jobs"]), "jobs_incomplete")
    for name in (PLAN_JOB, *REQUIRED_JOBS):
        found = [job for job in answer["jobs"] if job["name"] == name]
        require(len(found) == 1 and found[0]["status"] == "completed"
                and found[0]["conclusion"] == "success", "required_job_not_green")
        # Per job: "Re-run failed jobs" renews the run's time but keeps the older results.
        require(now - MAX_AGE <= timestamp(found[0]["started_at"]) <= now, "required_job_too_old")
    return head


def touches_connector(paths):
    return any(path.startswith(CONNECTOR_PREFIXES) or path in CONNECTOR_FILES
               or "connector" in path.lower() for path in paths)


def changed_paths():
    """Paths changed by the pull request: its merge ref against the base parent."""
    result = subprocess.run(["git", "diff", "--name-only", "--no-renames", "-z", "HEAD^1", "HEAD"],
                            check=True, stdout=subprocess.PIPE)
    return [path for path in result.stdout.decode("utf-8", "surrogateescape").split("\0") if path]


def plan(environment, get=github_get, paths=changed_paths, now=None):
    event = environment.get("GITHUB_EVENT_NAME")
    reuse, exclude, note = False, (), "full run"
    try:
        if event == "push":
            require(environment.get("GITHUB_REPOSITORY") == REPOSITORY, "other_repository")
            require(environment.get("GITHUB_REF") == f"refs/heads/{PRIMARY_BRANCH}", "other_branch")
            require(environment.get("GITHUB_RUN_ATTEMPT") == "1", "rerun_is_always_full")
            head = proven_head(environment.get("GITHUB_SHA", ""), get, now or datetime.now(timezone.utc))
            reuse, note = True, f"same tree as the green pull request head {head}"
        elif event == "pull_request":
            require(environment.get("GITHUB_BASE_REF") == PRIMARY_BRANCH, "other_base_branch")
            changed = paths()
            require(changed, "no_changed_paths")
            if not touches_connector(changed):
                exclude, note = REDUCED_CONNECTOR_EXCLUDE, "the Connector is untouched: reduced Connector grid"
    except NotProven as reason:
        note = f"full run ({reason})"
    except Exception as error:  # Any surprise must end in the full run, never in a skipped one.
        note = f"full run ({type(error).__name__})"
    return {"reuse": "true" if reuse else "false",
            "connector_exclude": json.dumps(list(exclude), separators=(",", ":"))}, note


def main():
    outputs, note = plan(os.environ)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
        for name, value in outputs.items():
            stream.write(f"{name}={value}\n")
    print("CI_PLAN", note, json.dumps(outputs))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as stream:
            stream.write(f"### CI plan\n\n{note}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
