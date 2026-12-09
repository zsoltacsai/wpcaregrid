# Security findings

What a finding is, how severity and confidence differ, how repeated scans are correlated, and who may change a finding's status. Overview: [SECURITY_ENGINE.md](SECURITY_ENGINE.md).

## Fields

`security_findings` (model `App\Models\SecurityFinding`):

| Field | Meaning |
| --- | --- |
| `uuid` | public identifier |
| `website_id` | the website; a finding never belongs to more than one |
| `first_scan_id`, `last_scan_id` | the scan that first saw it and the last scan that saw it |
| `type` | `vulnerability`, `integrity`, `suspicious_file`, `suspicious_database`, `suspicious_user`, `suspicious_cron`, `configuration` |
| `code` | what was found, e.g. `CORE_FILE_MODIFIED`, `PHP_REQUEST_EXECUTION`, `VULN_…` |
| `severity` | `low`, `medium`, `high`, `critical`, or empty ("Not rated") when a vulnerability source gives none |
| `confidence` | `low`, `medium`, `high`, `confirmed` |
| `status` | see the state machine below |
| `title`, `description` | plain text (see "Text") |
| `component` | `core`, `plugin:<slug>`, `theme:<slug>`, `uploads`, `wp-content`, `mu-plugins`, `option:<name>`, `user:<id>`, `cron:<hook>`, `config`, `posts` |
| `path` | relative to the WordPress root, for file findings |
| `evidence` | metadata from an allowlist (SECURITY_ENGINE.md, "Data transmitted"): hashes, sizes, dates, rule codes, line numbers, versions, IDs. Never file contents or database values |
| `occurrence_count` | scans that saw it |
| `first_seen_at`, `last_seen_at`, `resolved_at` | times |
| `status_changed_at`, `status_changed_by_user_id`, `status_note` | the last status change, by whom, and the operator's note |

Confirmed malware is not a separate type: it is a `suspicious_file` an operator confirmed (status `confirmed`, confidence `confirmed`), `SecurityFinding::isConfirmedMalware()`. Changing the type would change the finding's identity.

## Severity and confidence

They answer different questions and are stored separately:

- **Severity**: how bad it would be if it is what it looks like. From the rule (connector), the check (integrity, configuration) or the vulnerability source. A vulnerability with no rating in the source has no severity.
- **Confidence**: how sure the engine is that it is what it looks like.

| Confidence | Set by |
| --- | --- |
| low | a weak indicator on its own (obfuscation, a custom cron hook with a random name, a new administrator) |
| medium | a specific indicator (`eval()` of decoded data, PHP in uploads) or integrity evidence that is not conclusive (extra files) |
| high | a strong indicator (request data executed, webshell marker), combined indicators, an indicator in a file that also fails integrity, a checksum mismatch, a version inside a published vulnerable range |
| confirmed | **only** an operator with `security.manage`, by confirming the finding |

Scanners can never report `confirmed`: the server refuses such a result (`INVALID_RESULT`), and a later scan never lowers an operator's confirmation. How the connector combines rule confidences: MALWARE_SCANNING.md.

## Identity and deduplication

A finding is identified per website by a **fingerprint**: SHA-1 of type, code, component and path, except a suspicious file, which is identified by its **path** alone (its leading rule may change with a new rule set; it is still the same file). There is a unique index on (website, fingerprint), so a repeated scan never creates a duplicate.

When a scan reports a finding again (`FindingRecorder`):

- `last_seen_at`, `last_scan_id`, evidence, severity, title, code and component are updated; `occurrence_count` goes up by one (not twice for two parts of the same scan);
- confidence follows the scanner, except that `confirmed` is kept;
- while a false positive / ignored decision stands, severity and confidence stay at the level the decision was made at (a lower report does not lower them, see below);
- a report without a file hash keeps the last known `evidence.sha256` (the rest of the evidence follows the report): a scan that could not hash the file says nothing about its content, and dropping the hash would stop a later changed file from reopening a decided finding.

Resolution: when a scan **completes** a scanner (integrity, malware or vulnerability), the open and confirmed findings of that scanner's types that it did not see become `resolved` (`resolved_at` set). They are not deleted. A partial or failed scanner resolves nothing.

## State machine

Operator decisions (`FindingStatus::operatorTransitions()`, the only statuses anyone sets by hand, through `FindingDecisions` with `security.manage`):

```
open        → confirmed | false_positive | ignored
confirmed   → open (un-confirm) | false_positive | ignored
false_positive | ignored → open (reopen)
quarantined, remediated, resolved → (nothing by hand)
```

Set by the engine only:

```
confirmed → quarantined                        a completed quarantine
open | confirmed → remediated                  a completed repair or deactivation
quarantined → open                             the quarantine was undone: the file is back
open | confirmed → resolved                    a complete scan no longer sees it
resolved | quarantined | remediated → open     seen again by a scan
false_positive | ignored → open                seen again with a different file hash,
                                               or with a higher severity or confidence
```

Anything else is refused with `INVALID_TRANSITION`: an operator can never set `quarantined`, `remediated` or `resolved`, and controller input cannot jump states (the console validates the requested status and the service checks the transition). Customers have no way to change a finding.

Confirming sets confidence to `confirmed`; un-confirming (back to open, or to false positive/ignored) sets it to `high`.

A **false positive** or **ignored** decision covers the file hash and the severity and confidence it was made at. The finding stays decided while a scan keeps reporting the same hash (or no hash) with the same or a lower severity and confidence; it is reopened, because someone needs to look again, when:

- the file's SHA-256 changes ("Reopened: the file changed."), or
- the same file is reported with a higher severity or a higher confidence than decided, for example a new rule matches it or it now also fails integrity ("Reopened: reported with a higher severity or confidence than decided."). A rating where the finding had none ("Not rated") counts as higher; losing a rating does not.

While the decision stands, the stored severity and confidence stay at the decided level, so a lower report followed by a report back at the decided level is not an escalation. Such findings are never resolved by a scan that does not see them.

## Group decision

`FindingDecisions::decideGroup()` decides the open findings of **one website** and **one code** as a group, so a scan full of low-value noise (127 × `IMAGE_PHP_TAG_IN_IMAGE_DATA` JPEG hits on the pilot site) does not have to be clicked through one by one. It uses the same transition rule, the same fields and the same posture refresh as a single decision; it is not a second state machine.

| | |
| --- | --- |
| Allowed codes (`GROUP_CODES`) | `IMAGE_PHP_TAG_IN_IMAGE_DATA` (short PHP tag bytes inside JPEG entropy-coded data; usually a coincidence) and `UPLOADS_HTACCESS` (an `.htaccess` in uploads whose content matched no htaccess rule). Both are `suspicious_file` rules the connector reports as **low severity and low confidence** (MALWARE_SCANNING.md). Adding a code is a code change with its own review. |
| Per finding (`groupEligible()`) | type `suspicious_file`, code in `GROUP_CODES`, status `open`, severity `low`, confidence `low`, every rule in `evidence.rules` is an allowed code, and a valid `evidence.sha256`. A finding with the same code but a higher severity or confidence (for example confidence raised by an integrity hit), another matched rule, or no hash stays a single decision. |
| Statuses (`GROUP_STATUSES`) | `false_positive` or `ignored` only. Never `confirmed`, never `open`. |
| Never as a group | malware (confirmed findings), vulnerabilities, integrity findings (modified is not malware, and not noise either), database/user/cron/configuration findings, anything medium, high or critical. These keep the single decision. |
| Reason | required, plain text (`PlainText`), 10 to 500 characters; stored as the finding's `status_note`. |
| Who | `security.manage` (route `can:operator.security.manage` and the service itself). |
| Input | the browser names the website (URL), the code, the status, the reason, the confirmation, and the **count and set digest it showed**. It never names a finding or a finding status: the server selects website + code + `open` + `groupEligible()` under a row lock (`SELECT … FOR UPDATE` in one transaction). |
| Bound to the shown set | the page renders, per code, `FindingDecisions::groupDigest()`: SHA-256 over the `uuid:sha256` line of every eligible finding (the file hash as stored), in finding id order, as a hidden field next to the count. Under the lock the server recomputes the digest of the set it selected and decides only when count **and** digest equal what was submitted (`hash_equals`). Otherwise it refuses with `GROUP_CHANGED` and changes nothing: a finding that was resolved, a new finding (even when the count is the same), or a file hash that changed between showing and submitting. A finding that was not on the page is therefore never decided, and each decision is bound to the hashes the operator saw. The digest is not a secret and grants nothing: it only says which set the operator confirmed; a forged or malformed value refuses. |
| Idempotent | repeating a finished decision finds nothing open and changes nothing (no audit row). |
| Hash-bound | each finding keeps the file's SHA-256 it had when it was decided (its evidence); a later report without a hash keeps it. The single-decision reopen rule applies unchanged: a later scan reporting a different hash, or the same file with a higher severity or confidence than low/low, reopens that finding; the others stay decided. A reopened finding above low/low is no longer group-eligible and needs a single decision. |
| Side effects | none on the website: no job, scan, remediation or quarantine is queued; it works with `SECURITY_REMEDIATION_ENABLED=false`. Open incidents linked to decided findings get one timeline entry (`group`, `count`, `from`, `to`); no incident is opened, resolved or closed. |
| Audit | one `security.finding_group_status` row per decision: actor (operator user), website, `code`, `type`, `from`, `to`, `count`, `reason`, and `findings_digest` (the `groupDigest()` of the decided set, equal to the digest the operator confirmed). Customers do not see security events. |
| Linked incidents | a finding linked to an open incident can be part of the group when it is otherwise eligible (low/low, allowed code); the decision does not skip it. The incident only gets the timeline entry above and keeps its status; the operator should look at the incident before deciding. Excluding such findings from groups is a possible later rule change, not part of this decision. |

The operator console shows the groups at the top of the website's findings list (`/operator/websites/{uuid}/security`): code, number of eligible findings, low/low, how many with the same code need a single decision, decision, reason, a confirmation checkbox and "Mark N findings". The list shows for every decided finding the note, when and by whom (the operator's e-mail, or System for engine changes). Nothing on the page says a file or site is safe or clean. On production the form appears only while the `security_triage` surface is open for that website (PRODUCTION_OPERATOR_CONSOLE.md).

## New administrators

The first complete malware scan of a website records its administrators as the baseline (`summary.admins`, `summary.baseline = established`) without findings. Later scans report every administrator that was not an administrator at the previous complete scan as `NEW_ADMIN_ACCOUNT` (suspicious_user, high severity, **low** confidence: it may be legitimate), with user ID, login, registration date and roles. WP CareGrid's managed accounts are excluded. A flagged account stays flagged on later scans (being there at the previous scan does not make it known) until an operator marks the finding false positive or ignored.

## Text

Titles, descriptions and evidence values come from scanners and feeds and are untrusted. They are stored as **plain text** (`App\Security\PlainText`: control characters removed, whitespace collapsed, length capped; `<` and `>` are kept, so "Akismet <= 5.3" stays exactly that) and **escaped on output** by Blade. They are never passed through `strip_tags()` and never rendered as HTML. Tests check both that "Akismet <= 5.3" is shown intact and that HTML in a title is shown escaped, not executed.

## Audit

`security.finding_opened` (new, or reopened with `reopened: true`), `security.finding_confirmed`, `security.finding_status` (other operator decisions, with from/to), `security.finding_group_status` (a group decision, see above), `security.finding_quarantined`, `security.finding_remediated`, `security.quarantine_restored`. Operator decisions are also written to the timeline of the finding's open incidents.
