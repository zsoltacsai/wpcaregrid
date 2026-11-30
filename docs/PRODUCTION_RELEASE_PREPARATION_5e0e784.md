# Production release preparation — proposed candidate `5e0e784`

**Decision:** preparation only; production deployment is **NO-GO**.

> **GO-8 historical note — 2026-11-14:** This document and its manifest remain pinned
> to the proposed source candidate `5e0e784c69bcd5cfdcaa3f03a4734cb62ed40bd8`.
> When this note was first recorded, primary was `198e32d127c782bf80ff7ca837f06df82d50655a`
> after PRs #395, #396 and #385. Later that day, PR #384 was squash-merged as
> `28f9061f59c65be8958b67ea54642245a7456a57`; issue #174 is the source for any
> newer primary SHA. Neither primary commit replaces the immutable `5e0e784…`
> candidate, and this dossier does not designate either as a production candidate.
> The V3 controller prototype is in primary but is not connected to or installed as
> the production helper. Production remains NO-GO; runtime, migration, backup/restore
> and staging gates remain unresolved. CI runs `43625016661` (primary `198e32d…`)
> and `43629367775` (primary `28f9061…`) both completed successfully, 38/38 jobs;
> this is repository CI evidence only, not runtime acceptance.

- **Protected primary:** `claude/ecstatic-wozniak-oemyuf`
- **Proposed candidate:** `5e0e784c69bcd5cfdcaa3f03a4734cb62ed40bd8`
- **Exact-SHA CI:** [run 43386058267](https://github.com/zsoltacsai/wpcaregrid/actions/runs/43386058267), `completed/success`, 38/38 check runs successful.

**Machine-readable manifest:** [`PRODUCTION_RELEASE_CANDIDATE_5e0e784.json`](PRODUCTION_RELEASE_CANDIDATE_5e0e784.json)

The JSON is an immutable record for the proposed `5e0e784` snapshot. Its
`PROPOSED_NOT_APPROVED` and `NO_GO` values describe that proposal; it does not
identify a current or approved active production candidate. Check issue #174 for
current primary and release-candidate decisions. The preserved QA and AppSec
reports, including their source line references, are bound to the `5e0e784` tree;
later documentation edits can shift line numbers.

The candidate SHA is a verified source baseline, not a final release tag, deployment
record, or Owner activation authorization. Repository CI is not runtime acceptance.
No production or staging host was contacted for this preparation.

## Intended release scope

The only proposed first-release scope is the public Hungarian/English marketing
surface. Explicitly keep unavailable:

- customer registration, account creation, and operational authentication flows;
- checkout and all live payment processing;
- provisioning, subscription activation, and paid SaaS operations;
- Connector onboarding and customer-facing operational features that have not passed
  their own release gates.

Do not create a customer, order, payment, service, or Connector record during negative
acceptance tests. `STRIPE_ALLOW_LIVE_MODE` and payment credentials/configuration are
not to be changed as part of this preparation. The current production and staging
runtime state is **UNKNOWN** until freshly observed on the exact candidate.

## Independent QA and AppSec evidence

Both independent reviews inspected exact SHA
`5e0e784c69bcd5cfdcaa3f03a4734cb62ed40bd8`:

| Role | Decision | Agent/provider/model | Evidence artifact | SHA-256 |
| --- | --- | --- | --- | --- |
| Integration QA | PASS — source-level marketing-only route isolation only | T3 Code / Codex / `gpt-6-luna` | [`QA report`](release-evidence/qa-5e0e784.md) | `82d6b3ebef14fdde464fa173fbf5a91e11c496577647f4977ac8d3272a17dca4` |
| AppSec | BLOCKED — production acceptance pending fresh runtime proof of worker/scheduler fences | T3 Code / Codex / `gpt-6-luna` | [`AppSec report`](release-evidence/appsec-5e0e784.md) | `c58201104e2170cbc7f73db9da80f02ff596d515ce614eba8bb2e7a4357f6409` |

The reviewers did not access hosts, database credentials, customer data, or
secrets. Their reports are static-source assessments, not staging or production
acceptance. **Combined review gate: HOLD.** Do not reuse another commit's review. The report SHA-256 values establish the bytes of the files in this candidate tree, not independent proof of when or by whom the original report content was authored; the JSON manifest intentionally remains pinned and its `production_decision=NO_GO` is not a substitute for the HOLD review gate described here.

The release-review V3 record contract in
[`RELEASE_REVIEW_POLICY.md`](RELEASE_REVIEW_POLICY.md) requires a real PR number and
that PR's exact HEAD SHA. The candidate here is protected-primary merge baseline
`5e0e784…`, not the head of an open release PR. No V3 records have been posted;
do not misassociate either report with PR #382 or the documentation PR. Obtain
records only when the release candidate has a matching PR/head identity accepted by
the policy, then verify the published #174 comments.

## Staging acceptance procedure — planning only

Run only after the applicable Owner authorization and migration prerequisites are
independently satisfied. For the explicitly waived initial bootstrap on a new,
confirmed-empty dedicated production DB, a current backup/restore receipt is not a
precondition; this exception does not cover an unknown or existing database. Bind every observation to the
deployed SHA `5e0e784c69bcd5cfdcaa3f03a4734cb62ed40bd8`; preserve sanitized output and
do not export secrets, customer information, or raw environment files.

1. **Identity and source:** verify the staging host through its approved channel;
   record a non-secret host identity, deployed commit, clean release state, and the
   release manifest. Stop on any SHA mismatch.
2. **Boot and configuration:** verify application boot and `system:check` without
   printing secret values. Confirm production-like safety settings, HTTPS base URL,
   secure cookies, headers, trusted-proxy behavior, and error logging. Do not change
   values during this acceptance run.
3. **Database compatibility:** record server version, target migration inventory,
   migration status, and the approved privilege route. Run no migrations until the
   isolated rehearsal, approved trigger/DEFINER procedure, and separate deployment
   gates pass. The bootstrap receipt waiver is not migration approval.
4. **Public HU/EN pages:** in a real browser, check both language landing pages,
   navigation/language switching, text and assets, canonical links, redirects,
   informational pricing, responsive desktop/mobile layout, console errors, and
   network failures.
5. **HTTPS/security:** verify HTTP-to-HTTPS behavior, certificate validity,
   HSTS and other required security headers, secure cookie attributes, and no
   mixed-content requests.
6. **Negative feature checks:** confirm registration/account creation, customer
   authentication routes, checkout, payment/webhook activation, provisioning,
   Connector onboarding, and other unfinished customer/service routes are
   inaccessible. Confirm the tests created zero customer/order/payment/service
   records and did not enqueue operational work.
7. **Evidence:** record timestamp, exact SHA, browser/runtime versions, each check's
   PASS/FAIL/UNKNOWN, sanitized screenshots or test reports, and report hashes.
   A missing result remains UNKNOWN; any unexpected enabled customer/payment route
   is FAIL and stops acceptance.

No staging deployment, migration, setting change, customer transaction, or production
operation is authorized by this plan.

## Database migration and restore readiness

At this candidate, the repository contains 75 migration files. The trigger-creating
migrations are:

- `2026_11_02_000002_create_transition_v2_requests_table.php`
- `2026_11_02_000003_create_transition_history_events_table.php`

The open [PR #380](https://github.com/zsoltacsai/wpcaregrid/pull/380), exact test head
`eae459a79bc335a032e68d645f961963704d8eac`, ran a disposable MySQL 8.4.11 qualification
with binary logging ON, ROW format, and
`log_bin_trust_function_creators=OFF`. Its successful workflow
[43321682559](https://github.com/zsoltacsai/wpcaregrid/actions/runs/43321682559)
reports `least_privilege_path=UNRESOLVED_SUPER_ONLY`: the application account without
SUPER fails trigger installation with error 1419; only the tested SUPER-assisted
path created the triggers. This is a synthetic test result, not proof of current
production DB settings or privileges.

### Required procedure before any migration-bearing release

1. For a data-bearing release, restore a fresh verified backup associated with the
   application/configuration and exact release SHA to an isolated MySQL 8.4 clone,
   and prove the restore before migration rehearsal. For the Owner-accepted initial
   bootstrap only, use a disposable isolated clone initialized with the same
   supported MySQL version/configuration and a confirmed-empty application schema;
   rehearse the migrations there without inventing a source backup. The actual
   production target must still be a newly provisioned, confirmed-empty dedicated
   G1 production database, never the unidentified general `wpcaregrid` schema.
2. Inventory all 75 migrations from the exact candidate tree, identify trigger DDL,
   and rehearse the full sequence on the isolated clone prepared in step 1, with
   binary logging ON and trust-function-creators OFF. For empty bootstrap that clone
   starts with an empty application schema; for a data-bearing release it is restored
   from the verified backup. Capture partial-DDL state and recovery behavior.
3. Do not grant global SUPER to the application account and do not turn on
   `log_bin_trust_function_creators` as a workaround. No least-privilege trigger
   route is yet verified. A DBA-assisted operation must be designed and independently
   reviewed before use, with exact account/grant scope, approval, temporary grant and
   revoke evidence, trigger DEFINER identity, durable least-privilege definer grants,
   and checks that application writes continue to work after the DBA session ends.
4. Stop on any migration failure, unexpected ledger, partial DDL outside the rehearsed
   state, changed global MySQL setting, unrecognized trigger definer, or cleanup
   discrepancy. Preserve the failed database state for recovery analysis; do not run
   destructive `down()` migrations as rollback.
5. For a data-bearing release, recover only by restoring the verified backup into
   the isolated target using the approved restore procedure. Initial empty bootstrap
   has no pre-existing application data to restore; re-deploying old application
   code still does not reverse schema changes.

The exact grants, definer lifecycle, and production applicability remain **UNKNOWN**
until approved evidence exists. No production database or privilege change is
authorized here.

## Deployment-controller compatibility

The current [`PRODUCTION_MARKETING_RELEASE_RUNBOOK.md`](PRODUCTION_MARKETING_RELEASE_RUNBOOK.md)
still pins its production-helper source baseline to
`cf2a944c27a2a24dbdf1097bf0ba766e6edd48fe` and helper version 2.0.0. The current
[`RELEASE_REVIEW_POLICY.md`](RELEASE_REVIEW_POLICY.md) states V3 is not yet enforced
by that helper version. This is a documentation/policy compatibility gap: do not
assume the old helper manifest, hash set, review contract, or source identity is
valid for candidate `5e0e784…`. Reconcile and independently review the exact
controller/helper contract before any production authorization. No helper or host
configuration was changed by this preparation.

### Recovery objectives and rollback

For initial bootstrap only, the Owner accepts the existing-backup receipt prerequisite
as **PASS BY OWNER ACCEPTANCE**, on the condition that installation uses a newly
provisioned, confirmed-empty dedicated production DB. A pre-existing backup is not
expected for an empty DB. This is a policy acceptance, not evidence that recovery
targets have been achieved. It does not authorize changing the unidentified general
`wpcaregrid` schema, and does not waive a selected exact SHA, migration rehearsal,
trigger/DEFINER approval, runtime fences, or release authorization. Before customer
data or public traffic, required evidence includes at least one verified weekly
backup no older than 7 days, a configured recurring weekly schedule, integrity checks,
protected recovery for `.env`/`APP_KEY`, and a successful isolated restore measured
within the 8-hour RTO, plus structural/data checks. Daily database backups may remain
post-launch. Keep secret values out of reports and artifacts.

The weekly release-management automation does not currently implement a bootstrap
waiver input. This Owner acceptance does not create an automatic bypass in that
workflow; a tooling change requires a separately reviewed, narrowly scoped
implementation.

The application rollback is an exact-SHA code/configuration rollback through the
approved controller, with the public HTTP gate held closed on error. Database schema
recovery is the verified isolated backup restore path, not a code rollback. The
Owner has set the maximum acceptable recovery point (RPO/data loss) to **7 days**
and recovery time (RTO) to **8 hours**. These are target objectives only; weekly
backup freshness/integrity and restore performance have not been demonstrated on
the production recovery path. Backup retention and availability are not established
by repository CI.

## GO-6.4 diagnostic helper is separate

GO-6.4 is an optional host-diagnostics workstream, not a required application release
artifact or release-controller dependency. Its installation remains **HOLD** while
the Rackforest root-console identity/preflight is Owner-only; its first invocation
needs a separate exact-scope Owner GO. The helper itself reports DB privilege and
trigger facts as UNKNOWN and restore proof as NOT_PROVEN. It cannot satisfy the
database, backup, or restore gates above.

## Stop conditions and final activation gate

Keep production **NO-GO** if any of the following is missing, failed, stale, or
unverifiable: exact candidate CI; exact-SHA QA/AppSec; exact-SHA staging acceptance;
complete migration rehearsal; accepted trigger/DEFINER procedure; a confirmed new,
dedicated and empty production database for the explicitly waived initial bootstrap;
rollback decision; current feature/payment isolation; monitoring and error-response
plan; or the final Owner release GO. Before customer data or public traffic, verified
weekly backup and isolated restore evidence meeting the Owner-set 7-day RPO / 8-hour
RTO is also mandatory.

The final Owner GO must identify the exact application SHA, target host, authorized
window, migration and DBA procedure, smoke-test evidence, stop/rollback triggers,
the Owner-set RPO/RTO targets, and the marketing-only scope with all excluded
customer/payment features disabled. It must also identify backup/restore evidence
when that evidence is required; the 2026-11-30 bootstrap waiver is limited to initial
installation on a new dedicated empty production DB and supplies no release SHA or
migration authorization. This document grants no such authorization.
