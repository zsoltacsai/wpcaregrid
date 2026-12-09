<?php

namespace Tests\Feature\Security;

use App\Models\SecurityFinding;
use App\Models\SecurityIncident;
use App\Models\SecurityRemediation;
use App\Models\User;
use App\Models\Website;
use App\Models\WebsiteEvent;
use App\Models\WebsiteJob;
use App\Operator\Permission;
use App\Security\Confidence;
use App\Security\FindingDecisions;
use App\Security\FindingStatus;
use App\Security\FindingType;
use App\Security\IncidentService;
use App\Security\ScanType;
use App\Security\SecurityRefused;
use App\Security\Severity;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Queue;
use Tests\Concerns\EnforcesCsrf;
use Tests\Concerns\RunsSecurityScans;
use Tests\TestCase;

/**
 * Group decision of low/low suspicious_file findings (docs/SECURITY_FINDINGS.md, "Group decision"): the server picks
 * the findings from website + code + open, only GROUP_CODES, only false positive / ignored, a required bounded reason,
 * security.manage, audited, idempotent, hash-bound (the existing reopen rule), and nothing is queued on the website.
 */
class FindingGroupDecisionTest extends TestCase
{
    use EnforcesCsrf, RefreshDatabase, RunsSecurityScans;

    private const IMAGE = 'IMAGE_PHP_TAG_IN_IMAGE_DATA';

    private const REASON = 'Media library JPEGs from the theme demo import; sample of files reviewed.';

    protected function setUp(): void
    {
        parent::setUp();
        $this->setUpBackups(['manual' => true]);
        config(['security.remediation.enabled' => false]);
    }

    protected function tearDown(): void
    {
        $this->tearDownBackups();
        parent::tearDown();
    }

    private function lowFile(string $path, string $code = self::IMAGE, ?string $sha = null, string $severity = 'low', string $confidence = 'low'): array
    {
        return $this->suspiciousFile(path: $path, severity: $severity, confidence: $confidence, code: $code, sha: $sha);
    }

    /** One malware scan reporting these findings, as the connector does. */
    private function scanWith(array $site, array $findings): void
    {
        $scan = $this->requestScan($site, ScanType::Malware);
        $this->reportScan($site, $scan, $findings)->assertStatus(202);
    }

    /** The pilot shape: three noisy JPEGs, one .htaccess, one JPEG with medium confidence, one real upload finding. */
    private function pilotSite(string $url = 'https://company.example'): array
    {
        $site = $this->securitySite($url);
        $this->scanWith($site, [
            $this->lowFile('wp-content/uploads/2024/01/a.jpg'),
            $this->lowFile('wp-content/uploads/2024/01/b.jpg'),
            $this->lowFile('wp-content/uploads/2024/02/c.jpg'),
            $this->lowFile('wp-content/uploads/2024/02/d.jpg', confidence: 'medium'),
            $this->lowFile('wp-content/uploads/.htaccess', code: 'UPLOADS_HTACCESS'),
            $this->suspiciousFile(path: 'wp-content/uploads/ip-geo-api/index.php'),
        ]);

        return $site;
    }

    /**
     * Post a group decision. Without an explicit digest it sends the digest the page shows right now for that code
     * (the operator just loaded the page); tests that simulate a stale page pass the digest they captured earlier.
     */
    private function triage(Website $website, array $overrides = [])
    {
        $overrides += ['digest' => $this->shownDigest($website, $overrides['code'] ?? self::IMAGE)];

        return $this->post(route('operator.websites.security.triage', $website), $overrides + [
            'code' => self::IMAGE, 'status' => 'false_positive', 'reason' => self::REASON, 'count' => 3, 'confirm' => '1',
        ]);
    }

    /** The set digest the security page offers for this code now (a well-formed placeholder for codes it does not offer). */
    private function shownDigest(Website $website, string $code): string
    {
        foreach (app(FindingDecisions::class)->groups($website) as $group) {
            if ($group['code'] === $code) {
                return $group['digest'];
            }
        }

        return str_repeat('0', 64);
    }

    /** JSON columns do not keep key order on MySQL (keys come back sorted): compare the stored object, not its order. */
    private function assertSameData(array $expected, ?array $actual, string $message = ''): void
    {
        $this->assertNotNull($actual, $message);
        ksort($expected);
        ksort($actual);
        $this->assertSame($expected, $actual, $message);
    }

    private function manager(): User
    {
        return $this->asOperator([Permission::SecurityView, Permission::SecurityManage, Permission::WebsitesView]);
    }

    private function statuses(Website $website): array
    {
        return $website->securityFindings()->orderBy('path')->pluck('status', 'path')->map(fn (FindingStatus $s) => $s->value)->all();
    }

    public function test_a_group_decision_marks_exactly_the_eligible_open_findings_of_the_code(): void
    {
        $website = $this->pilotSite()['website'];
        $jobs = WebsiteJob::count();
        $this->assertSame(6, $website->refresh()->security_open_findings);
        $operator = $this->manager();
        $shown = $this->shownDigest($website, self::IMAGE);
        Queue::fake();

        $this->triage($website, ['digest' => $shown])->assertRedirect()->assertSessionHas('status', '3 findings with code '.self::IMAGE.' marked False positive.');

        $this->assertSame([
            'wp-content/uploads/.htaccess' => 'open',
            'wp-content/uploads/2024/01/a.jpg' => 'false_positive',
            'wp-content/uploads/2024/01/b.jpg' => 'false_positive',
            'wp-content/uploads/2024/02/c.jpg' => 'false_positive',
            'wp-content/uploads/2024/02/d.jpg' => 'open', // medium confidence: a single decision
            'wp-content/uploads/ip-geo-api/index.php' => 'open',
        ], $this->statuses($website));
        foreach ($website->securityFindings()->where('status', 'false_positive')->get() as $finding) {
            $this->assertSame($operator->id, $finding->status_changed_by_user_id);
            $this->assertSame(self::REASON, $finding->status_note);
            $this->assertNotNull($finding->status_changed_at);
            $this->assertSame(Confidence::Low, $finding->confidence, 'a group decision never touches confidence');
        }
        $this->assertSame(3, $website->refresh()->security_open_findings, 'the posture is recalculated');

        // Audited once, with who, the code, the count, the reason and the decided set's digest.
        $audit = WebsiteEvent::where('event', 'security.finding_group_status')->sole();
        $this->assertSame($website->id, $audit->website_id);
        $this->assertSame($operator->id, $audit->actor_user_id);
        $this->assertSame('operator', $audit->actor_type);
        $decided = $website->securityFindings()->where('status', 'false_positive')->orderBy('id')->get();
        $this->assertSame($shown, hash('sha256', $decided->map(fn ($f) => $f->uuid.':'.$f->sha256())->implode("\n")), 'the confirmed digest is the decided set');
        $this->assertSameData([
            'code' => self::IMAGE, 'type' => 'suspicious_file', 'from' => 'open', 'to' => 'false_positive', 'count' => 3,
            'reason' => self::REASON, 'findings_digest' => $shown,
        ], $audit->data);

        // Nothing runs on the website: no job, no remediation, nothing queued.
        $this->assertSame($jobs, WebsiteJob::count());
        $this->assertSame(0, SecurityRemediation::count());
        Queue::assertNothingPushed();
    }

    public function test_the_htaccess_code_is_a_group_of_its_own(): void
    {
        $website = $this->pilotSite()['website'];
        $this->manager();

        $this->triage($website, ['code' => 'UPLOADS_HTACCESS', 'status' => 'ignored', 'count' => 1])->assertSessionHas('status');

        $this->assertSame('ignored', $this->statuses($website)['wp-content/uploads/.htaccess']);
        $this->assertSame(['ignored' => 1, 'open' => 5], array_count_values($this->statuses($website)));
    }

    public function test_a_changed_file_hash_reopens_a_group_decided_finding(): void
    {
        $site = $this->pilotSite();
        $website = $site['website'];
        $this->manager();
        $this->triage($website)->assertSessionHas('status');

        // The same files again: the decision stands.
        $same = [$this->lowFile('wp-content/uploads/2024/01/a.jpg'), $this->lowFile('wp-content/uploads/2024/01/b.jpg'), $this->lowFile('wp-content/uploads/2024/02/c.jpg')];
        $this->scanWith($site, $same);
        $this->assertSame(['false_positive'], $website->securityFindings()->where('code', self::IMAGE)->where('path', '!=', 'wp-content/uploads/2024/02/d.jpg')->pluck('status')->map->value->unique()->values()->all());

        // b.jpg changed: it reopens, the other two stay decided.
        $this->scanWith($site, [$same[0], $this->lowFile('wp-content/uploads/2024/01/b.jpg', sha: str_repeat('e', 64)), $same[2]]);
        $b = $website->securityFindings()->where('path', 'wp-content/uploads/2024/01/b.jpg')->sole();
        $this->assertSame(FindingStatus::Open, $b->status);
        $this->assertSame('Reopened: the file changed.', $b->status_note);
        $this->assertNull($b->status_changed_by_user_id);
        $this->assertSame('false_positive', $this->statuses($website)['wp-content/uploads/2024/01/a.jpg']);
        $this->assertSame('false_positive', $this->statuses($website)['wp-content/uploads/2024/02/c.jpg']);
        $this->assertSame(1, WebsiteEvent::where('event', 'security.finding_opened')->get()->filter(fn ($e) => ($e->data['reopened'] ?? false) === true)->count());
    }

    public function test_a_group_decision_holds_for_the_same_hash_and_low_low_only(): void
    {
        $site = $this->pilotSite();
        $website = $site['website'];
        $this->manager();
        $this->triage($website)->assertSessionHas('status');

        // a.jpg reported without a hash: still decided, its hash kept. b.jpg same hash but medium confidence (e.g. it
        // now also fails integrity): reopened, and with medium it is no longer group-eligible. c.jpg unchanged.
        $noHash = $this->lowFile('wp-content/uploads/2024/01/a.jpg');
        unset($noHash['evidence']['sha256']);
        $this->scanWith($site, [$noHash, $this->lowFile('wp-content/uploads/2024/01/b.jpg', confidence: 'medium'), $this->lowFile('wp-content/uploads/2024/02/c.jpg')]);

        $a = $website->securityFindings()->where('path', 'wp-content/uploads/2024/01/a.jpg')->sole();
        $this->assertSame(FindingStatus::FalsePositive, $a->status);
        $this->assertSame(hash('sha256', 'wp-content/uploads/2024/01/a.jpg'), $a->sha256());
        $b = $website->securityFindings()->where('path', 'wp-content/uploads/2024/01/b.jpg')->sole();
        $this->assertSame(FindingStatus::Open, $b->status);
        $this->assertSame('Reopened: reported with a higher severity or confidence than decided.', $b->status_note);
        $this->assertFalse(FindingDecisions::groupEligible($b));
        $this->assertSame('false_positive', $this->statuses($website)['wp-content/uploads/2024/02/c.jpg']);
    }

    public function test_repeating_a_decision_changes_nothing(): void
    {
        $website = $this->pilotSite()['website'];
        $this->manager();
        $shown = $this->shownDigest($website, self::IMAGE);
        $this->triage($website, ['digest' => $shown])->assertSessionHas('status');
        $before = $website->securityFindings()->orderBy('id')->get(['status', 'status_changed_at', 'status_note'])->toArray();
        $this->travel(5)->minutes();

        // The same form posted again (double submit, back button): nothing is open, nothing changes.
        $this->triage($website, ['digest' => $shown])->assertSessionHas('status', 'No open findings with code '.self::IMAGE.' are left for a group decision. Nothing changed.');

        $this->assertSame($before, $website->securityFindings()->orderBy('id')->get(['status', 'status_changed_at', 'status_note'])->toArray());
        $this->assertSame(1, WebsiteEvent::where('event', 'security.finding_group_status')->count());
    }

    public function test_a_count_that_no_longer_matches_changes_nothing(): void
    {
        $site = $this->pilotSite();
        $website = $site['website'];
        $this->manager();
        $shown = $this->shownDigest($website, self::IMAGE);

        // A scan found one more noisy JPEG after the page was loaded with 3.
        $this->scanWith($site, [$this->lowFile('wp-content/uploads/2024/01/a.jpg'), $this->lowFile('wp-content/uploads/2024/01/b.jpg'),
            $this->lowFile('wp-content/uploads/2024/02/c.jpg'), $this->lowFile('wp-content/uploads/2024/03/e.jpg')]);

        $this->triage($website, ['digest' => $shown])->assertSessionHas('operator_error', fn ($flash) => $flash['code'] === 'GROUP_CHANGED');
        $this->assertSame(0, $website->securityFindings()->whereNotIn('status', ['open', 'resolved'])->count());
        $this->assertSame(0, WebsiteEvent::where('event', 'security.finding_group_status')->count());
    }

    public function test_a_swapped_set_with_the_same_count_changes_nothing(): void
    {
        $site = $this->pilotSite();
        $website = $site['website'];
        $this->manager();
        $shown = $this->shownDigest($website, self::IMAGE); // a, b, c

        // After the page was loaded: c.jpg is gone (resolved by a complete scan) and e.jpg is new. Still 3 eligible.
        $this->scanWith($site, [$this->lowFile('wp-content/uploads/2024/01/a.jpg'), $this->lowFile('wp-content/uploads/2024/01/b.jpg'),
            $this->lowFile('wp-content/uploads/2024/03/e.jpg')]);
        $this->assertSame('resolved', $this->statuses($website)['wp-content/uploads/2024/02/c.jpg']);
        $this->assertSame(3, collect(app(FindingDecisions::class)->groups($website))->firstWhere('code', self::IMAGE)['eligible']);
        $before = $this->statuses($website);

        $this->triage($website, ['digest' => $shown, 'count' => 3])->assertSessionHas('operator_error', fn ($flash) => $flash['code'] === 'GROUP_CHANGED');

        $this->assertSame($before, $this->statuses($website), 'the never-shown e.jpg stays open, nothing is decided');
        $this->assertSame('open', $this->statuses($website)['wp-content/uploads/2024/03/e.jpg']);
        $this->assertSame(0, WebsiteEvent::where('event', 'security.finding_group_status')->count());

        // The page loaded again shows the new set; deciding that one works.
        $this->triage($website)->assertSessionHas('status');
        $this->assertSame('false_positive', $this->statuses($website)['wp-content/uploads/2024/03/e.jpg']);
    }

    public function test_a_file_hash_that_changed_after_the_page_was_loaded_changes_nothing(): void
    {
        $site = $this->pilotSite();
        $website = $site['website'];
        $this->manager();
        $shown = $this->shownDigest($website, self::IMAGE);

        // Same three findings, but b.jpg now has another hash: the operator never saw this file content.
        $this->scanWith($site, [$this->lowFile('wp-content/uploads/2024/01/a.jpg'), $this->lowFile('wp-content/uploads/2024/01/b.jpg', sha: str_repeat('e', 64)),
            $this->lowFile('wp-content/uploads/2024/02/c.jpg')]);
        $b = $website->securityFindings()->where('path', 'wp-content/uploads/2024/01/b.jpg')->sole();
        $this->assertSame([FindingStatus::Open, str_repeat('e', 64)], [$b->status, $b->sha256()]);

        $this->triage($website, ['digest' => $shown, 'count' => 3])->assertSessionHas('operator_error', fn ($flash) => $flash['code'] === 'GROUP_CHANGED');

        $this->assertSame(0, $website->securityFindings()->whereIn('status', ['false_positive', 'ignored'])->count());
        $this->assertSame(0, WebsiteEvent::where('event', 'security.finding_group_status')->count());
    }

    public function test_the_digest_is_required_and_a_forged_one_changes_nothing(): void
    {
        $website = $this->pilotSite()['website'];
        $this->manager();
        $before = $this->statuses($website);
        $shown = $this->shownDigest($website, self::IMAGE);

        foreach (['', 'abc', strtoupper($shown), substr($shown, 0, 63), $shown.'0', str_repeat('g', 64)] as $malformed) {
            $this->triage($website, ['digest' => $malformed])->assertSessionHasErrors('digest');
        }
        $this->post(route('operator.websites.security.triage', $website), ['code' => self::IMAGE, 'status' => 'false_positive', 'reason' => self::REASON, 'count' => 3, 'confirm' => '1'])
            ->assertSessionHasErrors('digest');
        // Well formed, right count, but not this set (for example the other code's digest, or the empty set's).
        foreach ([$this->shownDigest($website, 'UPLOADS_HTACCESS'), hash('sha256', ''), str_repeat('a', 64)] as $forged) {
            $this->triage($website, ['digest' => $forged])->assertSessionHas('operator_error', fn ($flash) => $flash['code'] === 'GROUP_CHANGED');
        }

        $this->assertSame($before, $this->statuses($website));
        $this->assertSame(0, WebsiteEvent::where('event', 'security.finding_group_status')->count());
    }

    public function test_codes_and_statuses_outside_the_group_rule_are_refused(): void
    {
        $site = $this->pilotSite();
        $website = $site['website'];
        $this->scanWith($site, [$this->integrityFinding()]);
        $this->manager();
        $before = $this->statuses($website);

        foreach (['UPLOADS_EXECUTABLE_FILE', 'CORE_FILE_MODIFIED', 'PHP_REQUEST_EXECUTION', 'image_php_tag_in_image_data', 'IMAGE_CONTAINS_PHP'] as $code) {
            $this->triage($website, ['code' => $code, 'count' => 1])->assertSessionHas('operator_error', fn ($flash) => $flash['code'] === 'GROUP_NOT_ALLOWED');
        }
        foreach (['confirmed', 'open', 'resolved', 'remediated', 'quarantined', 'nonsense'] as $status) {
            $this->triage($website, ['status' => $status])->assertSessionHasErrors('status');
        }
        // The browser cannot name findings: extra input is ignored, the server's set is used.
        $foreign = $website->securityFindings()->where('code', 'UPLOADS_EXECUTABLE_FILE')->sole();
        $this->triage($website, ['code' => 'UPLOADS_EXECUTABLE_FILE', 'findings' => [$foreign->uuid], 'count' => 1])->assertSessionHas('operator_error');

        $this->assertSame($before, $this->statuses($website));
        $this->assertSame(0, WebsiteEvent::where('event', 'security.finding_group_status')->count());
    }

    public function test_only_low_low_suspicious_files_with_allowed_rules_and_a_hash_are_eligible(): void
    {
        $base = fn (array $o = []) => new SecurityFinding($o + [
            'type' => FindingType::SuspiciousFile, 'code' => self::IMAGE, 'severity' => Severity::Low, 'confidence' => Confidence::Low,
            'status' => FindingStatus::Open, 'evidence' => ['rules' => [self::IMAGE], 'sha256' => str_repeat('a', 64)],
        ]);
        $this->assertTrue(FindingDecisions::groupEligible($base()));
        $this->assertTrue(FindingDecisions::groupEligible($base(['code' => 'UPLOADS_HTACCESS', 'evidence' => ['rules' => ['UPLOADS_HTACCESS'], 'sha256' => str_repeat('b', 64)]])));

        foreach ([
            'integrity' => ['type' => FindingType::Integrity],
            'vulnerability' => ['type' => FindingType::Vulnerability],
            'suspicious database' => ['type' => FindingType::SuspiciousDatabase],
            'medium severity' => ['severity' => Severity::Medium],
            'high severity' => ['severity' => Severity::High],
            'critical severity' => ['severity' => Severity::Critical],
            'not rated' => ['severity' => null],
            'medium confidence' => ['confidence' => Confidence::Medium],
            'high confidence' => ['confidence' => Confidence::High],
            'confirmed (malware)' => ['status' => FindingStatus::Confirmed, 'confidence' => Confidence::Confirmed],
            'already false positive' => ['status' => FindingStatus::FalsePositive],
            'resolved' => ['status' => FindingStatus::Resolved],
            'other code' => ['code' => 'UPLOADS_EXECUTABLE_FILE'],
            'another rule matched too' => ['evidence' => ['rules' => [self::IMAGE, 'PHP_EVAL_DECODED'], 'sha256' => str_repeat('a', 64)]],
            'no rules' => ['evidence' => ['sha256' => str_repeat('a', 64)]],
            'no hash' => ['evidence' => ['rules' => [self::IMAGE]]],
            'bad hash' => ['evidence' => ['rules' => [self::IMAGE], 'sha256' => 'abc']],
        ] as $label => $override) {
            $this->assertFalse(FindingDecisions::groupEligible($base($override)), $label);
        }
        $this->assertSame(['IMAGE_PHP_TAG_IN_IMAGE_DATA', 'UPLOADS_HTACCESS'], FindingDecisions::GROUP_CODES);
        $this->assertSame([FindingStatus::FalsePositive, FindingStatus::Ignored], FindingDecisions::GROUP_STATUSES);
    }

    public function test_security_manage_is_required_by_the_route_and_the_service(): void
    {
        $website = $this->pilotSite()['website'];
        $before = $this->statuses($website);

        $this->asOperator(array_values(array_filter(Permission::cases(), fn ($p) => $p !== Permission::SecurityManage)));
        $this->triage($website)->assertForbidden();
        $this->assertSame($before, $this->statuses($website));

        $decisions = app(FindingDecisions::class);
        foreach ([$this->operator([Permission::SecurityView, Permission::SecurityScan, Permission::SecurityRemediate]), $website->customer->user] as $user) {
            try {
                $decisions->decideGroup($website, self::IMAGE, FindingStatus::FalsePositive, $user, self::REASON, 3, $this->shownDigest($website, self::IMAGE));
                $this->fail('decided without security.manage');
            } catch (SecurityRefused $e) {
                $this->assertSame('NOT_AUTHORIZED', $e->errorCode);
            }
        }
        $this->assertSame($before, $this->statuses($website));
        $this->assertSame(0, WebsiteEvent::where('event', 'security.finding_group_status')->count());
    }

    public function test_a_customer_cannot_reach_the_group_decision(): void
    {
        $website = $this->pilotSite()['website'];
        $before = $this->statuses($website);

        $this->actingAs($website->customer->user)->post(route('operator.websites.security.triage', $website), [
            'code' => self::IMAGE, 'status' => 'false_positive', 'reason' => self::REASON, 'count' => 3, 'confirm' => '1',
        ])->assertRedirect(route('operator.login'));
        $this->assertSame($before, $this->statuses($website));
    }

    public function test_a_decision_on_one_website_never_touches_another(): void
    {
        $mine = $this->pilotSite()['website'];
        $other = $this->pilotSite('https://other-customer.example')['website'];
        $this->manager();

        $this->triage($mine)->assertSessionHas('status');

        $this->assertSame(3, $mine->securityFindings()->where('status', 'false_positive')->count());
        $this->assertSame(['open'], $other->securityFindings()->pluck('status')->map->value->unique()->values()->all());
        $this->assertSame(6, $other->refresh()->security_open_findings);
        $this->assertSame(0, WebsiteEvent::where('website_id', $other->id)->where('event', 'security.finding_group_status')->count());

        // An unknown website is a 404, nothing changes.
        $this->post('/operator/websites/123e4567-e89b-42d3-a456-0000000000ff/security/triage', ['code' => self::IMAGE, 'status' => 'ignored', 'reason' => self::REASON, 'count' => 3, 'confirm' => '1'])->assertNotFound();
        $this->assertSame(4, $other->securityFindings()->where('code', self::IMAGE)->where('status', 'open')->count());
    }

    public function test_the_reason_and_the_confirmation_are_required_and_bounded(): void
    {
        $website = $this->pilotSite()['website'];
        $this->manager();
        $before = $this->statuses($website);

        $this->triage($website, ['reason' => ''])->assertSessionHasErrors('reason');
        $this->triage($website, ['reason' => 'too short'])->assertSessionHasErrors('reason');
        $this->triage($website, ['reason' => '          short     '])->assertSessionHasErrors('reason');
        $this->triage($website, ['reason' => str_repeat('x', 501)])->assertSessionHasErrors('reason');
        $this->triage($website, ['confirm' => null])->assertSessionHasErrors('confirm');
        $this->triage($website, ['count' => 0])->assertSessionHasErrors('count');
        $this->triage($website, ['count' => 'all'])->assertSessionHasErrors('count');
        $this->assertSame($before, $this->statuses($website));

        // Control characters do not count towards the minimum, and the stored reason is plain text.
        try {
            app(FindingDecisions::class)->decideGroup($website, self::IMAGE, FindingStatus::Ignored, $this->operator([Permission::SecurityManage]), "\x00\x01\x02\x03\x04\x05\x06\x07\x08 ok", 3, $this->shownDigest($website, self::IMAGE));
            $this->fail('accepted a reason without content');
        } catch (SecurityRefused $e) {
            $this->assertSame('REASON_REQUIRED', $e->errorCode);
        }
        $this->triage($website, ['reason' => "Reviewed\n  the <b>JPEG</b>\tfiles."])->assertSessionHas('status');
        $this->assertSame('Reviewed the <b>JPEG</b> files.', $website->securityFindings()->where('status', 'false_positive')->first()->status_note);
        $this->triage($website, ['reason' => str_repeat('y', 500), 'code' => 'UPLOADS_HTACCESS', 'count' => 1])->assertSessionHas('status');
        $this->assertSame(500, mb_strlen(WebsiteEvent::where('event', 'security.finding_group_status')->latest('id')->first()->data['reason']));
    }

    public function test_the_group_decision_needs_the_csrf_token(): void
    {
        $website = $this->pilotSite()['website'];
        $this->manager();
        $this->enforceCsrf();

        $this->assertSame(419, $this->triage($website)->getStatusCode());
        $this->assertSame(0, $website->securityFindings()->where('status', 'false_positive')->count());
    }

    public function test_open_incidents_get_one_timeline_entry(): void
    {
        $website = $this->pilotSite()['website'];
        $manager = $this->manager();
        $incident = app(IncidentService::class)->open($website, 'Uploads review', Severity::Low, 'operator:'.$manager->id,
            $website->securityFindings()->whereIn('path', ['wp-content/uploads/2024/01/a.jpg', 'wp-content/uploads/2024/01/b.jpg', 'wp-content/uploads/ip-geo-api/index.php'])->get()->all());
        $events = $incident->events()->count();

        $this->triage($website)->assertSessionHas('status');

        $entry = $incident->events()->latest('id')->first();
        $this->assertSame($events + 1, $incident->events()->count());
        $this->assertSame('finding', $entry->type);
        $this->assertSameData(['group' => self::IMAGE, 'count' => 2, 'from' => 'open', 'to' => 'false_positive'], $entry->data);
        $this->assertSame(1, SecurityIncident::count(), 'no incident is opened or closed');
    }

    public function test_the_page_offers_the_groups_and_shows_who_decided(): void
    {
        $website = $this->pilotSite()['website'];
        $operator = $this->manager();

        $page = $this->get(route('operator.websites.security', $website))->assertOk();
        $page->assertSee('data-triage-code="'.self::IMAGE.'"', false)->assertSee('data-triage-code="UPLOADS_HTACCESS"', false)
            ->assertSee('3 open findings')->assertSee('1 more open finding with this code needs a single decision', false)
            ->assertSee('Mark 3 findings')->assertSee('Mark 1 finding')
            ->assertSee('action="'.route('operator.websites.security.triage', $website).'"', false)
            ->assertSee('name="digest" value="'.$this->shownDigest($website, self::IMAGE).'"', false);
        $block = $this->between($page->getContent());
        $this->assertStringNotContainsString('name="findings[]"', $block, 'the group form names no finding');
        foreach (['safe', 'clean', 'secure', 'malware-free'] as $claim) {
            $this->assertStringNotContainsStringIgnoringCase($claim, $block);
        }

        $this->triage($website)->assertSessionHas('status');
        $this->get(route('operator.websites.security', [$website, 'status' => 'false_positive']))->assertOk()
            ->assertSee(self::REASON)->assertSee($operator->email)->assertSee('data-testid="finding-decided"', false);

        // Without security.manage the group form is not offered.
        $this->asOperator([Permission::SecurityView, Permission::WebsitesView]);
        $this->get(route('operator.websites.security', $website))->assertOk()->assertDontSee('data-testid="finding-triage"', false);
    }

    private function between(string $html): string
    {
        $start = strpos($html, 'data-testid="finding-triage"');
        $this->assertNotFalse($start);

        return substr($html, $start, strpos($html, '<table', $start) - $start);
    }
}
