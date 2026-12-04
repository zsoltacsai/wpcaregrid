<?php

namespace App\Release;

/**
 * The owner surfaces the production_owner profile can open, each switched on by name in
 * PRODUCTION_OWNER_SURFACES (comma separated). Authentication paths are not a surface: they
 * are always part of the profile. Only GET/HEAD reads that need no outbound call are listed.
 * An unknown name opens nothing; an empty list opens only the sign-in paths.
 */
final class ProductionOwnerSurfaces
{
    public const DEFAULT = ['dashboard'];

    private const UUID = '[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}';

    /** @var array<string, array{paths: list<string>, patterns: list<string>}> */
    public const SURFACES = [
        'dashboard' => ['paths' => ['/owner'], 'patterns' => []],
        'customers_read' => ['paths' => ['/owner/customers'], 'patterns' => ['~^/owner/customers/'.self::UUID.'$~D']],
        'websites_read' => ['paths' => ['/owner/websites'], 'patterns' => ['~^/owner/websites/'.self::UUID.'$~D']],
        'operators_read' => ['paths' => ['/owner/operators'], 'patterns' => ['~^/owner/operators/[0-9]+$~D']],
    ];

    /** @return list<string> the known surface names that are switched on */
    public function enabled(): array
    {
        $configured = config('marketing_release.production_owner_surfaces', self::DEFAULT);
        if (! is_array($configured)) {
            return [];
        }

        return array_values(array_filter(
            array_unique($configured),
            static fn ($name): bool => is_string($name) && array_key_exists($name, self::SURFACES),
        ));
    }

    public function allowsRead(string $path): bool
    {
        foreach ($this->enabled() as $name) {
            $surface = self::SURFACES[$name];
            if (in_array($path, $surface['paths'], true)) {
                return true;
            }
            foreach ($surface['patterns'] as $pattern) {
                if (preg_match($pattern, $path) === 1) {
                    return true;
                }
            }
        }

        return false;
    }

    /** @return list<string> */
    public static function parse(mixed $raw): array
    {
        if ($raw === null) {
            return self::DEFAULT; // the variable is absent
        }
        if (! is_string($raw)) {
            return []; // an explicit value that is not a list (for example false) opens nothing
        }

        return array_values(array_filter(array_map(
            static fn (string $name): string => strtolower(trim($name)),
            explode(',', $raw),
        ), static fn (string $name): bool => $name !== ''));
    }
}
