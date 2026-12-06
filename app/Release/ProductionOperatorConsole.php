<?php

namespace App\Release;

use App\Models\User;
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
 * Routes keep their own guards, per-route operator permissions (can:operator.*), scoped bindings and CSRF.
 * Every operator path that is not listed here stays a 404 for every method: restore, remediation, quarantine undo,
 * admin access (maintenance and full), updates, pairing, disconnect, compatibility check, scan cancel, incident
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

        return $problems;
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
     * customer account, and a pinned e-mail. Checked on every request (EnsureOperator), so removing an e-mail
     * from the list ends that operator's session on the next request after the configuration is reloaded.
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
                    return true;
                }
            }
        }

        return false;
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
