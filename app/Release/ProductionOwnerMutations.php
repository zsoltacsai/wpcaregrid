<?php

namespace App\Release;

use Illuminate\Http\Request;

/**
 * Owner changes the production_owner profile may let through, each switched on by name in PRODUCTION_OWNER_MUTATIONS
 * (docs/PRODUCTION_OPERATOR_CONSOLE.md, "Owner mutations"). Closed by default: deploying this code changes nothing.
 *
 * It is not a profile of its own: ProductionOwnerProfile::allowsRequest() asks this class only after the identity, MFA,
 * host, header and method-override checks have passed, and still runs the live database probe afterwards. Each name
 * lists fixed, method-exact, anchored path patterns; nothing else opens. The list is read strictly: an absent or empty
 * value opens nothing, and anything that is not the canonical lowercase comma-separated list of known names (blanks,
 * empty items, repeats, upper case, an unknown name) closes every owner mutation, it never opens a guessed subset.
 *
 * The only PUT is the operator permission form. A browser form sends it as a real POST with the body field _method=PUT
 * (Blade's @method('PUT')); allowsFormOverride() accepts exactly that, for that path only, while the name is open. A
 * real PUT, a query-string _method or a method-override header stays a 404.
 *
 * The gate authorizes nobody. Behind it the owner guard, mandatory MFA, the owner pin, can:owner.*, CSRF, the route
 * throttles and App\Owner\OperatorAccounts (which refuses the sensitive permissions on production) all still apply.
 */
final class ProductionOwnerMutations
{
    /** The canonical PRODUCTION_OWNER_MUTATIONS grammar: lowercase names joined by single commas, nothing else. */
    private const LIST = '/^[a-z][a-z0-9_]*(?:,[a-z][a-z0-9_]*)*$/D';

    /** An owner-area operator id: the operatorUser binding takes digits only; no leading zero, no sign. */
    private const ID = '[1-9][0-9]{0,18}';

    /**
     * Name => method => exact path patterns. There is no wildcard and no GET: reads are ProductionOwnerSurfaces.
     *
     * @var array<string, array{POST: list<string>, PUT: list<string>}>
     */
    public const MUTATIONS = [
        'operators_manage' => [
            'POST' => [
                '~^/owner/operators$~D',
                '~^/owner/operators/'.self::ID.'/disable$~D',
                '~^/owner/operators/'.self::ID.'/enable$~D',
                '~^/owner/operators/'.self::ID.'/invitation$~D',
            ],
            'PUT' => [
                '~^/owner/operators/'.self::ID.'/permissions$~D',
            ],
        ],
    ];

    /** Whether the environment asked for any owner mutation (also when the profile or the list refuses it). */
    public function requested(): bool
    {
        $raw = config('marketing_release.production_owner_mutations');

        return $raw !== null && $raw !== '';
    }

    /**
     * Why the requested owner mutations stay closed. Fixed codes, never values.
     *
     * @return list<string>
     */
    public function problems(): array
    {
        $problems = [];
        if (config('marketing_release.production_owner_enabled') !== true || config('marketing_release.profile') !== 'production_owner') {
            $problems[] = 'production_owner_not_eligible';
        }
        $names = self::parse(config('marketing_release.production_owner_mutations'));
        if ($names === null) {
            $problems[] = 'owner_mutations_malformed';
        } elseif (array_diff($names, array_keys(self::MUTATIONS)) !== []) {
            $problems[] = 'owner_mutation_unknown';
        }

        return $problems;
    }

    /** @return list<string> the owner mutations open right now; empty unless every condition holds */
    public function enabled(): array
    {
        if ($this->problems() !== []) {
            return [];
        }

        return self::parse(config('marketing_release.production_owner_mutations')) ?? [];
    }

    /**
     * The one accepted method override: a real POST whose body carries _method=PUT, to an open PUT path. No header
     * and no query-string override; the gate refuses the override headers before this runs anyway.
     */
    public function allowsFormOverride(Request $request): bool
    {
        return $request->getRealMethod() === 'POST'
            && $request->method() === 'PUT'
            && $request->request->get('_method') === 'PUT'
            && ! $request->query->has('_method')
            && ! $request->headers->has('x-http-method-override')
            && $this->matches('PUT', $request->getPathInfo());
    }

    /** The caller has already proven identity, host, headers and the method override; the database probe still follows. */
    public function allowsRequest(Request $request): bool
    {
        return match ($request->method()) {
            'POST' => $request->getRealMethod() === 'POST' && $this->matches('POST', $request->getPathInfo()),
            // A PUT only through the exact browser form override, never a real PUT.
            'PUT' => $this->allowsFormOverride($request),
            default => false,
        };
    }

    private function matches(string $method, string $path): bool
    {
        foreach ($this->enabled() as $name) {
            foreach (self::MUTATIONS[$name][$method] as $pattern) {
                if (preg_match($pattern, $path) === 1) {
                    return true;
                }
            }
        }

        return false;
    }

    /**
     * PRODUCTION_OWNER_MUTATIONS, strictly. Absent or empty: nothing. Anything that is not the canonical lowercase,
     * comma-separated list without blanks, empty items or repeated names: null (malformed, closes every mutation).
     *
     * @return list<string>|null
     */
    public static function parse(mixed $raw): ?array
    {
        if ($raw === null || $raw === '') {
            return [];
        }
        if (! is_string($raw) || preg_match(self::LIST, $raw) !== 1) {
            return null;
        }
        $names = explode(',', $raw);

        return count($names) === count(array_unique($names)) ? $names : null;
    }
}
