# CI: no repeated work

Owner decision of 2027-01-02: use less runner time. Measured on the push run of `bf5d9a53`: 7,855 runner seconds (131 minutes), 44 of 51 jobs being Connector lanes, for a tree that had passed the same jobs in its pull request minutes earlier.

## Working rules

1. **One open pull request at a time.** The next one is opened after the merge (and, when it is to be released, after the release). Work can be prepared on a local branch meanwhile.
2. **Security and Dependabot updates come first**, before any feature waiting for its turn. Several open Dependabot pull requests are combined into one.
3. Push finished work: every push to an open pull request is a CI run.

## What a run does (`scripts/ci_plan.py`, job "Plan")

| Run | Work |
|---|---|
| Pull request that touches the Connector, its dependencies or a workflow | everything |
| Any other pull request | everything, with 6 Connector lanes instead of 44: PHP 8.4 with WordPress 7.1 and 7.2 on SQLite, MySQL 8.4 and MariaDB 10.11 |
| Merge (push to the primary branch) with proof | the required checks report the pull request's result |
| Merge without proof, a re-run of a merge run, manual dispatch | everything |

The proof for a merge, all of it read from GitHub: a merge commit of exactly one merged pull request of this repository; the same git tree as the pull request's head; the head contained the base; the run was made against the primary branch (the Plan job's name records it, because changing a pull request's base starts no new run); the newest `ci.yml` run of that head is completed and green, each required job once and successful; each of these jobs started at most 24 hours ago, because the advisory checks depend on the day. Anything missing or unexpected, or an API error, means the full run. If the Plan job itself fails, every job runs.

The required checks keep their names, each exactly once in a run, because the release helper and the branch rule look for them. The helper reads the pull request's own run as well, so a release still rests on a complete green run.

**To force a full run on a merge commit:** "Re-run all jobs" on its CI run ("Re-run failed jobs" does not do it). Two tools also look for single steps of the server job, which a reused run does not have, and refuse without them: the staging controller (`scripts/verify-release-ci.py`) and the weekly candidate admission (`scripts/weekly_release_management.py`). Before using either, force the full run.

The marketing browser tests run on pull requests only; the branch rule requires an up-to-date branch, so the merge has the same tree.

Dependabot: one open version update per ecosystem and no automatic rebase (each would be a full run). Security updates are not limited by this.
