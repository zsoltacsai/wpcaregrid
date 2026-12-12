# Release and artifact retention — design (proposal, not implemented)

**Status 2026-12-12: proposal.** Nothing in this document is installed or enabled. It needs an Owner decision on the
rules (section 4) before any code is written.

## 1. Problem

Production keeps every released application tree and every uploaded artifact. Measured on the production host on
2026-12-12 (45 GB free of 79 GB; no space alarm yet):

| Path | Size | What it holds |
|---|---:|---|
| `/var/www/wpcaregrid-production/releases` | 2.4 GB, 39 trees | one immutable tree per released SHA, about 60 MB each |
| `/var/lib/wpcaregrid-deploy/production/inbox` | 2.1 GB | one root-owned `<SHA>.tar` per intake |
| `/var/lib/wpcaregrid-deploy/production/incoming` | 2.1 GB | deploy-owned transfer directory (same naming) |
| `…/production/vendor-archive` | 135 MB | archived old shared vendor |

At the current rate (about 30 to 40 releases a week during the pilot) the artefacts grow by roughly 3 GB a week.
Helper 2.1.42 never removes any of them. The vendor generations directory
(`releases/.vendor-generations`) is explicitly outside this proposal: the helper "never installs, updates or
garbage-collects" it (PRODUCTION_HELPER_INSTALL_2_1_42.md).

## 2. What must never be deleted

The helper re-verifies a release as "released" when it is the live release, the previous release at the start of a
deploy, a rollback target, or a receipt-backed recovery target (`deployment_backend_v2_1_42.py`, around the
`released=True` paths). A retention rule that removes any of these breaks rollback or recovery. Therefore:

1. the release `current` points to;
2. the previous release recorded by the last receipt or an open journal;
3. every release named by an open transaction, `RECOVERY_REQUIRED` state or pending journal;
4. the base SHA of any interrupted activation;
5. the vendor generation referenced by any kept release.

Everything else is only a candidate.

## 3. Options

| | A. New helper version (2.1.43) | B. Separate small root tool |
|---|---|---|
| Where | inside the privileged helper (about 14 000 lines across entrypoint, backend, transaction, contract) | one root script plus a systemd timer, no helper change |
| Review and install | full helper ceremony: manifest, pins, B-style install, V3.2 review, several root runs | one script, one unit, normal PR plus root install |
| Knowledge of live/previous/rollback | native | must be read from `current`, receipts and journals (read-only) |
| Risk | new privileged code path in the release helper | new root deletion path, but narrow and dry-run first |
| Recommended | no | **yes** |

Recommendation: **B**, a standalone tool that defaults to a dry run. It only reads helper state and deletes. It
never creates, activates or modifies a release. It must refuse to run while the jobs fence is closed, a deploy lock
is held, or any journal is open.

## 4. Proposed rules (Owner decision needed)

1. Keep the newest **N = 5** release trees by release time, plus every release protected in section 2.
2. Delete an `inbox/<SHA>.tar` only when a durable PASS receipt exists for that SHA **and** the SHA is not among
   the protected or kept releases.
3. Never touch `.vendor-generations`, `retired`, `shared`, `state`, `database-backups` or receipts.
4. A deletion run writes one audit line per removed path (SHA, size, reason) to the journal, and a summary
   (kept, removed, bytes freed) that the monitoring can read.
5. First run is always `--dry-run` and prints the plan. A run with `--apply` needs the Owner's explicit GO and the
   plan hash from the dry run.
6. Rollback depth after the change: current + previous + 4 more. Older rollbacks need the artefact again from
   Git (the commit remains; only the deployed tree and tar are removed).

Expected effect with N = 5: about 2 GB freed from `releases` and about 2 GB from `inbox` on the first run, then
a flat footprint.

## 5. Open questions

1. Is `incoming` emptied by the helper after intake? Measured 2.1 GB there, so it may only be a copy; the tool
   must not assume. To be inspected with root before implementation.
2. Where exactly is the previous release recorded after a PASS (receipt field or state file)? To be confirmed
   from `deployment_transaction_v2_1_42.py` before the tool reads it.
3. Should N be 3, 5 or 10? The proposal uses 5.

## 6. Acceptance for the implementation PR

- Unit tests with a fake root layout: protected releases survive, a held lock or open journal stops the tool, a
  missing receipt keeps the tar, dry run deletes nothing.
- AppSec review of the deletion path (path canonicalisation, symlink handling, no deletion outside the three roots)
  and integration QA review, then the normal release and root-install steps with the Owner's GO.

## 7. Owner decisions (2026-12-12) and implementation

Owner accepted section 4 (N = 5), accepted deleting `inbox` tarballs after a PASS receipt, and chose option B.

Implementation: `scripts/wpcaregrid_release_retention.py` with `scripts/tests/release_retention_test.py`
(CI: `.github/workflows/release-retention.yml`). Facts established from the helper source (open questions 1 and 2):

- `inbox/<SHA>.tar` is a root-owned **copy** of the deploy-owned `incoming/<SHA>.tar`; the controller only refuses a
  conflicting file under the same name. Both copies of a retired SHA can therefore go.
- A PASS receipt (`receipts/deploy-*.json`) carries `application_sha`, `previous_sha`, `completed_at`. The live
  release is the `current` symlink. The helper takes `state/deploy.lock` (`flock`) for a deploy, and the jobs fence
  marker is `state/workers-disabled`.

Behaviour: the tool takes the deploy lock exclusively and refuses while the fence is closed. It keeps the newest 5
PASS releases, the live release, the previous release of the live release and of the last three deploys. Removal
candidates are limited to 40-hex release directories and `<40-hex>.tar` files that have a PASS receipt; nothing else
(`.vendor-generations`, `retired`, `shared`, unknown names, symlinks) is ever touched. It prints a plan with a hash;
`--apply <hash>` deletes only that plan. The first production run is a dry run; the apply needs the Owner's GO.

Audit and ordering: an apply run appends one JSON line per removed path (path, bytes, reason) and a summary line
(kept, removed, freed bytes, plan hash) to `/var/log/wpcaregrid-release-retention.log` (root, 0600). Receipts are
ordered by `completed_at`, ties by receipt file name. The tool refuses while `state/` holds a fence, maintenance
marker, temp file, `phase2b-*` journal or any `db-release-*.json` whose state is not `COMPLETE`, and when any root is
a symlink; deletion runs relative to pinned directory descriptors and refuses if an object changed after planning.

Measured production `state/` (2026-12-12 dry run): `deploy.lock`, `database-release.lock`, `jobs.lock`,
`bootstrap-install.json` (COMPLETE), 36 `db-release-*.json` (all COMPLETE), `maintenance` (the static bootstrap
fixture canary `WPCG-FIXTURE-CANARY-v1`), `phase2b-rehearsal-*.json` (CLEANED, cleanup verified) and
`phase2b-dba-receipt-*.json` (schema 1). The tool accepts exactly these shapes; any other content or name still refuses.
