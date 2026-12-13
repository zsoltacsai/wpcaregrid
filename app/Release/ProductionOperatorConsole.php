<?php

namespace App\Release;

use App\Models\User;
use App\Models\Website;
use Illuminate\Contracts\Session\Session;
use Illuminate\Http\Request;

/**
 * The operator console on the production_owner profile (docs/PRODUCTION_OPERATOR_CONSOLE.md).
 *
 * It is not a profile of its own: ProductionOwnerProfile::allowsRequest() asks this class only after the identity,
 * MFA, host, header, method-override checks have passed, and still runs the live database probe afterwards. This
 * class adds a fixed, method-exact, path-exact allowlist of operator paths, grouped in named surfaces, and only while
 *  - PRODUCTION_OPERATOR_CONSOLE_ENABLED is on (read strictly, and only when production_owner is eligible),
 *  - remediation, operator full admin and live restore are exactly off (ProductionSafetySwitches),
 *  - staff MFA is required,
 *  - PRODUCTION_OPERATOR_EMAILS names at least one valid e-mail and nothing else, and
 *  - PRODUCTION_OPERATOR_SURFACES is a canonical list of known surface names (or empty).
 * Any problem closes the whole console (every operator path 404), it never narrows it to a guessed subset.
 *
 * Only the pinned e-mails can sign in, finish MFA, activate an invitation or keep a session (allowsUser()).
 * The action surfaces (security_scan, backup_run, compat_check, backup_download, security_triage, update_run) act only on the
 * websites listed in PRODUCTION_OPERATOR_WEBSITE_IDS; an empty or malformed list keeps all of them closed.
 *
 * Sessions: the global gate answers 404 before the session starts, so closing the console blocks operators but signs
 * nobody out. Every production operator session is therefore bound, when it is signed in, to a hard absolute lifetime
 * (SESSION_MAX_MINUTES from sign-in, whatever the activity) and to the console configuration (sessionEpoch(): the
 * pinned e-mails, surfaces, website list, the switch and PRODUCTION_OPERATOR_SESSION_EPOCH). EnsureOperator refuses a
 * session whose stamp is missing, expired or from another configuration, so any configuration change or an epoch
 * bump invalidates every older operator session at its next use.
 * Routes keep their own guards, per-route operator permissions (can:operator.*), scoped bindings and CSRF.
 * Every operator path that is not listed here stays a 404 for every method: restore, remediation, quarantine undo,
 * admin access (maintenance and full), updates, pairing, disconnect, scan cancel, single finding decisions, incident
 * changes and incident backups or admin access. A test classifies every operator route (route census).
 *
 * The production release helper (2.1.40) reads PRODUCTION_OPERATOR_CONSOLE_ENABLED, PRODUCTION_OPERATOR_SURFACES and
 * the surface name 'websites_read' (which opens ~^/operator$~D): anonymous GET /operator then answers the guest
 * redirect to /operator/login. These names are a contract; a test pins them.
 */
final class ProductionOperatorConsole
{
    private const UUID = '[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}';

    /** The canonical PRODUCTION_OPERATOR_SURFACES grammar: lowercase names joined by single commas, nothing else. */
    private const SURFACE_LIST = '/^[a-z][a-z0-9_]*(?:,[a-z][a-z0-9_]*)*$/D';

    /** The sign-in surface: always part of an enabled console (naming it is allowed and changes nothing). */
    public const AUTH = 'auth';

    /** Surfaces that act on one website (connector work, a download or a finding decision): only the listed websites. */
    public const ACTION_SURFACES = ['security_scan', 'backup_run', 'compat_check', 'backup_download', 'security_triage', 'update_run'];

    /** Hard absolute lifetime of a production operator session, counted from sign-in (not from the last request). */
    public const SESSION_MAX_MINUTES = 60;

    /** Session key of the sign-in stamp (time and configuration epoch). */
    public const SESSION_KEY = 'production_operator_console.stamp';

    /** PRODUCTION_OPERATOR_SESSION_EPOCH: a plain non-negative integer, at most 10 digits, no sign or blanks. */
    private const EPOCH = '/^(?:0|[1-9][0-9]{0,9})$/D';

    /**
     * Surface name => method => exact path patterns. GET also answers HEAD. There is no wildcard: each pattern is
     * anchored and names one route shape.
     *
     * @var array<string, array{GET: list<string>, POST: list<string>}>
     */
    public const SURFACES = [
        'auth' => [
            'GET' => ['~^/operator/login$~D', '~^/operator/mfa$~D', '~^/operator/mfa/setup$~D', '~^/operator/mfa/recovery-codes$~D'],
            'POST' => ['~^/operator/login$~D', '~^/operator/mfa$~D', '~^/operator/mfa/setup$~D', '~^/operator/logout$~D'],
        ],
        'websites_read' => [
            'GET' => [
                '~^/operator$~D',
                '~^/operator/websites$~D',
                '~^/operator/websites/'.self::UUID.'$~D',
                '~^/operator/websites/'.self::UUID.'/monitoring$~D',
                '~^/operator/activity$~D',
            ],
            'POST' => [],
        ],
        'backups_read' => [
            'GET' => ['~^/operator/backups$~D'],
            'POST' => [],
        ],
        'security_read' => [
            'GET' => [
                '~^/operator/security$~D',
                '~^/operator/websites/'.self::UUID.'/security$~D',
                '~^/operator/websites/'.self::UUID.'/security/incidents/'.self::UUID.'$~D',
            ],
            'POST' => [],
        ],
        'security_scan' => [
            'GET' => [],
            'POST' => ['~^/operator/websites/'.self::UUID.'/security/scans$~D'],
        ],
        'backup_run' => [
            'GET' => [],
            'POST' => ['~^/operator/websites/'.self::UUID.'/backups$~D'],
        ],
        // Internal support download of one stored backup object (OperatorBackupDownloads); needs operator backups.download.
        'backup_download' => [
            'GET' => [],
            'POST' => ['~^/operator/websites/'.self::UUID.'/backups/'.self::UUID.'/download/(?:files|database|manifest)$~D'],
        ],
        // Read-only evidence refresh (GET_INVENTORY + SITE_HEALTH through RequestCompatibilityCheck), nothing else.
        'compat_check' => [
            'GET' => [],
            'POST' => ['~^/operator/websites/'.self::UUID.'/compatibility-check$~D'],
        ],
        // One update for one website (RequestUpdate: pinned target version, pre-update backup first) closing an
        // unknown update outcome (audit only) and recording a manual functional check (no job, nothing on the site). Needs operator updates.run. UpdateController also refuses, in production,
        // a website whose backup policy does not require a pre-update backup (PRE_UPDATE_BACKUP_NOT_REQUIRED).
        'update_run' => [
            'GET' => [],
            'POST' => [
                '~^/operator/websites/'.self::UUID.'/updates$~D',
                '~^/operator/websites/'.self::UUID.'/updates/'.self::UUID.'/close-unknown$~D',
                '~^/operator/websites/'.self::UUID.'/updates/'.self::UUID.'/verification$~D',
            ],
        ],
        // Group decision (false positive / ignored) of the low/low suspicious_file codes in FindingDecisions::GROUP_CODES;
        // needs operator security.manage. Queues nothing. Single finding decisions stay closed.
        'security_triage' => [
            'GET' => [],
            'POST' => ['~^/operator/websites/'.self::UUID.'/security/triage$~D'],
        ],
    ];

    /** Whether the environment asked for the console at all (also when the profile refused it). */
    public function requested(): bool
    {
        return config('marketing_release.production_operator_console_requested') === true;
    }

    public function enabled(): bool
    {
        return config('marketing_release.production_operator_console_enabled') === true
            && $this->featureProblems() === [];
    }

    /**
     * Every reason the console must stay closed although it was switched on. Fixed codes, never values.
     *
     * @return list<string>
     */
    public function featureProblems(): array
    {
        $problems = array_map(
            static fn (string $switch): string => $switch.'_not_off',
            app(ProductionSafetySwitches::class)->problems(),
        );
        if (config('staff_mfa.required') !== true) {
            $problems[] = 'staff_mfa_not_required';
        }
        $emails = self::parseEmails(config('marketing_release.production_operator_emails'));
        if ($emails === null) {
            $problems[] = 'operator_emails_invalid';
        } elseif ($emails === []) {
            $problems[] = 'operator_emails_missing';
        }
        $surfaces = self::parseSurfaces(config('marketing_release.production_operator_surfaces'));
        if ($surfaces === null) {
            $problems[] = 'operator_surfaces_malformed';
        } elseif (array_diff($surfaces, array_keys(self::SURFACES)) !== []) {
            $problems[] = 'operator_surface_unknown';
        }
        if (self::parseEpoch(config('marketing_release.production_operator_session_epoch')) === null) {
            $problems[] = 'operator_session_epoch_invalid';
        }

        return $problems;
    }

    /**
     * Why the action surfaces stay closed although they are named (the rest of the console stays open). Fixed codes.
     *
     * @return list<string>
     */
    public function actionScopeProblems(): array
    {
        $named = self::parseSurfaces(config('marketing_release.production_operator_surfaces')) ?? [];
        if (array_intersect($named, self::ACTION_SURFACES) === []) {
            return [];
        }
        $ids = self::parseWebsiteIds(config('marketing_release.production_operator_website_ids'));

        return match (true) {
            $ids === null => ['operator_website_ids_invalid'],
            $ids === [] => ['operator_website_ids_missing'],
            default => [],
        };
    }

    /** @return list<string> the websites (lowercase UUIDs) the action surfaces may act on; empty when missing or invalid */
    public function websiteIds(): array
    {
        return self::parseWebsiteIds(config('marketing_release.production_operator_website_ids')) ?? [];
    }

    /** Defence in depth for the action controllers: the surface is open and this website is listed. */
    public function allowsWebsiteAction(Website $website, string $surface): bool
    {
        return in_array($surface, self::ACTION_SURFACES, true)
            && in_array($surface, $this->surfaces(), true)
            && in_array(strtolower((string) $website->uuid), $this->websiteIds(), true);
    }

    /**
     * The configuration a production operator session is bound to. An HMAC (keyed with the application key) of the
     * switch, the pinned e-mails, the surfaces, the website list and PRODUCTION_OPERATOR_SESSION_EPOCH: the session
     * table never holds the e-mail list itself. Null while the epoch value is invalid (no session can be valid then).
     */
    public function sessionEpoch(): ?string
    {
        $epoch = self::parseEpoch(config('marketing_release.production_operator_session_epoch'));
        $key = config('app.key');
        if ($epoch === null || ! is_string($key) || $key === '') {
            return null;
        }
        $emails = $this->allowedEmails();
        sort($emails);
        $ids = $this->websiteIds();
        sort($ids);

        return hash_hmac('sha256', (string) json_encode([
            'v' => 1,
            'enabled' => config('marketing_release.production_operator_console_enabled') === true,
            'emails' => $emails,
            'surfaces' => self::parseSurfaces(config('marketing_release.production_operator_surfaces')),
            'website_ids' => $ids,
            'epoch' => $epoch,
        ], JSON_THROW_ON_ERROR), 'wpcg-operator-session|'.$key);
    }

    /** Called when an operator sign-in completes: the session starts its absolute lifetime under this configuration. */
    public function stampSession(Session $session): void
    {
        $session->put(self::SESSION_KEY, ['at' => now()->getTimestamp(), 'epoch' => $this->sessionEpoch() ?? '']);
    }

    /** The session was signed in under the current configuration less than SESSION_MAX_MINUTES ago. */
    public function sessionValid(Session $session): bool
    {
        return $this->sessionProblem($session) === null;
    }

    /**
     * Why the session may not continue, as a fixed code for the audit row (never a value), or null when it may:
     * stamp_missing (no or malformed stamp, or no valid epoch now), configuration_changed (signed in under another
     * console configuration or epoch) or lifetime_expired (SESSION_MAX_MINUTES since sign-in, or a stamp from the future).
     */
    public function sessionProblem(Session $session): ?string
    {
        $stamp = $session->get(self::SESSION_KEY);
        $epoch = $this->sessionEpoch();
        if ($epoch === null || ! is_array($stamp) || ! is_int($stamp['at'] ?? null) || ! is_string($stamp['epoch'] ?? null)) {
            return 'stamp_missing';
        }
        if (! hash_equals($epoch, $stamp['epoch'])) {
            return 'configuration_changed';
        }
        $age = now()->getTimestamp() - $stamp['at'];

        return $age >= 0 && $age < self::SESSION_MAX_MINUTES * 60 ? null : 'lifetime_expired';
    }

    /** @return list<string> the pinned operator e-mails (lowercase); empty when the list is missing or invalid */
    public function allowedEmails(): array
    {
        return self::parseEmails(config('marketing_release.production_operator_emails')) ?? [];
    }

    /** @return list<string> the surfaces open right now, sign-in first; empty while the console is closed */
    public function surfaces(): array
    {
        if (! $this->enabled()) {
            return [];
        }
        $named = self::parseSurfaces(config('marketing_release.production_operator_surfaces')) ?? [];

        return array_values(array_unique([self::AUTH, ...$named]));
    }

    /**
     * May this login use the operator console on production? An active operator (verified, not disabled), no
     * customer account, and a pinned e-mail. Checked on every console request that the release gate lets through
     * (EnsureOperator): while the console is open, removing an e-mail ends that operator's session at the next request
     * after the configuration is reloaded. A closed console blocks before this runs (see sessionValid()).
     */
    public function allowsUser(?User $user): bool
    {
        return $user !== null && $user->isActiveOperator() && $this->allowsInvitedOperator($user);
    }

    /** The activation step: the invited operator is not verified yet, everything else is the same as allowsUser(). */
    public function allowsInvitedOperator(?User $user): bool
    {
        return $user !== null && $this->enabled()
            && $user->isOperator() && $user->operator_disabled_at === null
            && ! $user->customer()->exists()
            && in_array(strtolower((string) $user->email), $this->allowedEmails(), true);
    }

    /** The caller has already proven identity, host, headers and method; the database probe still follows. */
    public function allowsRequest(Request $request): bool
    {
        $method = match ($request->method()) {
            'GET', 'HEAD' => 'GET',
            'POST' => 'POST',
            default => null,
        };
        if ($method === null) {
            return false;
        }
        $path = $request->getPathInfo();
        foreach ($this->surfaces() as $name) {
            foreach (self::SURFACES[$name][$method] as $pattern) {
                if (preg_match($pattern, $path) === 1) {
                    return ! in_array($name, self::ACTION_SURFACES, true) || $this->listedWebsitePath($path);
                }
            }
        }

        return false;
    }

    /** The website UUID of an action path is in PRODUCTION_OPERATOR_WEBSITE_IDS (case-insensitive, like the route binding). */
    private function listedWebsitePath(string $path): bool
    {
        return preg_match('~^/operator/websites/('.self::UUID.')/~D', $path, $match) === 1
            && in_array(strtolower($match[1]), $this->websiteIds(), true);
    }

    /**
     * PRODUCTION_OPERATOR_SURFACES, strictly. Absent or empty: no surface (sign-in only). Anything that is not the
     * canonical lowercase, comma-separated list without blanks, empty items or repeated names: null (malformed).
     *
     * @return list<string>|null
     */
    public static function parseSurfaces(mixed $raw): ?array
    {
        if ($raw === null || $raw === '') {
            return [];
        }
        if (! is_string($raw) || preg_match(self::SURFACE_LIST, $raw) !== 1) {
            return null;
        }
        $names = explode(',', $raw);

        return count($names) === count(array_unique($names)) ? $names : null;
    }

    /**
     * PRODUCTION_OPERATOR_WEBSITE_IDS, strictly. Absent or empty: no website. Every comma-separated item must be a UUID
     * (surrounding blanks and case are ignored); one empty or invalid item makes the whole list invalid (null).
     *
     * @return list<string>|null
     */
    public static function parseWebsiteIds(mixed $raw): ?array
    {
        if ($raw === null || $raw === '') {
            return [];
        }
        if (! is_string($raw)) {
            return null;
        }
        $ids = [];
        foreach (explode(',', $raw) as $item) {
            $id = strtolower(trim($item));
            if (preg_match('/^'.self::UUID.'$/D', $id) !== 1) {
                return null;
            }
            $ids[] = $id;
        }

        return array_values(array_unique($ids));
    }

    /** PRODUCTION_OPERATOR_SESSION_EPOCH, strictly: the canonical digits as a string, or null when invalid. */
    public static function parseEpoch(mixed $raw): ?string
    {
        if (is_int($raw) && $raw >= 0) {
            $raw = (string) $raw;
        }

        return is_string($raw) && preg_match(self::EPOCH, $raw) === 1 ? $raw : null;
    }

    /**
     * PRODUCTION_OPERATOR_EMAILS, strictly. Absent or empty: no e-mail. Every comma-separated item must be a valid
     * e-mail (surrounding blanks and case are ignored); one empty or invalid item makes the whole list invalid (null).
     *
     * @return list<string>|null
     */
    public static function parseEmails(mixed $raw): ?array
    {
        if ($raw === null || $raw === '') {
            return [];
        }
        if (! is_string($raw)) {
            return null;
        }
        $emails = [];
        foreach (explode(',', $raw) as $item) {
            $email = strtolower(trim($item));
            if ($email === '' || filter_var($email, FILTER_VALIDATE_EMAIL) === false) {
                return null;
            }
            $emails[] = $email;
        }

        return array_values(array_unique($emails));
    }
}
