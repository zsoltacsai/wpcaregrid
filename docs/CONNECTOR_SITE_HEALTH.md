# Connector 0.4.9 — individual WordPress Site Health items

The SITE_HEALTH job runs a fixed allowlist of core direct tests from
`WP_Site_Health::get_instance()->get_tests()['direct']`. Filter-added tests and
replacement callables are ignored. `skip_cron` tests are skipped. The sole async
exception is core's page-cache method (production environments only), which
runs first and performs three bounded homepage requests. No new endpoint or remote job type exists.
Heartbeat sends the last saved report; restore's existing post-check does not run
these extra tests.

Each `site_health.<key>` finding contains the plain-text result title (191
characters maximum) and a message restricted to `Security|Performance|Other` plus
`good|recommended|critical|unknown`. Categories come from core's localized badge
label; unrecognized categories become Other. Descriptions, HTML actions, URLs,
paths and exception details are never copied into messages. At most 25 item
findings plus the seven existing checks fit the server's 50-finding limit.

Severity rule: good is pass; recommended is warning; critical is fail with the
critical flag **only for Security**. Performance and Other critical results are
warnings. Thus a missing page cache or slow server response can require attention,
but cannot cause critical overall health or a critical wordpress.health alert.
Cached `site_health` counts are informational/pass (unknown if absent): the
transient has no category data, so counts alone cannot justify attention. Existing
critical homepage/theme/plugin-loading checks and unified health rules are unchanged.

Execution has a five-second monotonic scheduling deadline, checked before and
after each test. Each HTTP call is limited to one second or the remaining budget,
zero redirects and 1 MiB. Exceptions produce unknown and subsequent tests continue
only while budget remains. HTTP hooks and database error-display state are restored
in finally; database diagnostics from core tests are suppressed to avoid leaking
site details. As with other in-process WordPress checks, PHP cannot portably preempt
a blocking database call or third-party hook inside a core method. The deadline
bounds scheduling and HTTP timeouts, not arbitrary plugin execution. Tests omitted
by the deadline are not presented as passed. This is a partial direct-test snapshot,
not the complete admin Site Health screen or an execution guarantee for host plugins.

Server review: HealthIngest accepts the stable IDs and persists bounded findings;
RunWebsiteProbe consumes overall status and finding count, never parses the word
"critical" in an item message. Customer and operator views use Blade escaping for
both label and message. Customer explanatory text is available in English/Hungarian.
No database migrations, commercial rule changes or new deployment configuration.
