<?php

namespace App\Deployment;

/**
 * Read-only check of an `nginx -T` dump: can the HTTPS server block of a host accept
 * a Connector backup chunk?
 *
 * nginx compares the request body with client_max_body_size of the location chosen
 * for the ORIGINAL URI, before try_files hands it to /index.php. A directive inside
 * `location = /index.php` therefore has no effect for /api/v1/connector/... requests;
 * the limit has to be set at server (or http) level, and no location of that server may
 * lower it again. The nginx default is 1m, which answered 413 to the first production
 * backup (docs/PROJECT_STATUS.md).
 *
 * Minimum = backup.upload.max_chunk_size + HEADROOM_BYTES. The documented value for new
 * hosts (docs/DEPLOYMENT.md) is RECOMMENDED_BYTES. Only server names, file names and
 * sizes are reported; no other configuration value is ever returned.
 */
final class NginxUploadLimit
{
    /** Request overhead allowance above one raw chunk body. */
    public const HEADROOM_BYTES = 1024 * 1024;

    /** The value docs/DEPLOYMENT.md prescribes for new hosts. */
    public const RECOMMENDED_BYTES = 16 * 1024 * 1024;

    /** nginx's built-in client_max_body_size. */
    public const NGINX_DEFAULT_BYTES = 1024 * 1024;

    private const DIRECTIVE = 'client_max_body_size';

    public static function minimumBytes(): int
    {
        return (int) config('backup.upload.max_chunk_size') + self::HEADROOM_BYTES;
    }

    /**
     * @return array{pass: bool, minimum: int, recommended: int, servers: list<array{file: string, names: list<string>, limit: int|null, source: string, ok: bool, problems: list<string>}>, problems: list<string>}
     */
    public static function check(string $dump, string $host): array
    {
        try {
            return self::evaluate($dump, strtolower(trim($host)));
        } catch (\InvalidArgumentException $e) {
            // Fixed messages only; never a configuration value.
            return ['pass' => false, 'minimum' => self::minimumBytes(), 'recommended' => self::RECOMMENDED_BYTES, 'servers' => [], 'problems' => [$e->getMessage()]];
        }
    }

    /** @return array{pass: bool, minimum: int, recommended: int, servers: list<array{file: string, names: list<string>, limit: int|null, source: string, ok: bool, problems: list<string>}>, problems: list<string>} */
    private static function evaluate(string $dump, string $host): array
    {
        $minimum = self::minimumBytes();
        $problems = [];
        $servers = [];
        $tree = self::parse(self::tokens($dump));

        // Directives outside server/location blocks can only live in http context
        // (client_max_body_size is not allowed in main, events or stream).
        $httpLimits = [];
        foreach (self::outsideServers($tree) as $node) {
            $httpLimits[] = self::size($node);
        }
        $httpLimit = self::strictest($httpLimits);

        foreach (self::servers($tree) as $server) {
            $names = self::serverNames($server['children']);
            if (! self::matches($names, $host) || ! self::isTls($server['children'])) {
                continue;
            }

            $own = array_values(array_filter($server['children'], fn ($n) => $n['name'] === self::DIRECTIVE));
            $serverProblems = [];
            if ($own !== []) {
                $limit = self::strictest(array_map(self::size(...), $own));
                $source = 'server block';
            } elseif ($httpLimit !== false) {
                $limit = $httpLimit;
                $source = 'http block';
            } else {
                $limit = self::NGINX_DEFAULT_BYTES;
                $source = 'nginx default, no directive';
            }

            if (! self::enough($limit, $minimum)) {
                $serverProblems[] = 'server-level limit '.self::format($limit).' is below the minimum '.self::format($minimum);
            }

            foreach (self::locationLimits($server['children']) as [$location, $locationLimit]) {
                if (! self::enough($locationLimit, $minimum)) {
                    $serverProblems[] = "location {$location} lowers the limit to ".self::format($locationLimit);
                }
            }

            $servers[] = [
                'file' => $server['file'],
                'names' => $names,
                'limit' => $limit,
                'source' => $source,
                'ok' => $serverProblems === [],
                'problems' => $serverProblems,
            ];
        }

        if ($servers === []) {
            $problems[] = "no HTTPS server block with server_name {$host} found";
        }

        $pass = $problems === [] && collect($servers)->every(fn ($s) => $s['ok']);

        return ['pass' => $pass, 'minimum' => $minimum, 'recommended' => self::RECOMMENDED_BYTES, 'servers' => $servers, 'problems' => $problems];
    }

    /** nginx size syntax: bytes, k, m or g; 0 = unlimited (null). */
    public static function parseSize(string $value): ?int
    {
        if (! preg_match('/^(\d{1,12})([kKmMgG]?)$/', $value, $m)) {
            throw new \InvalidArgumentException('client_max_body_size has an unreadable value');
        }
        $bytes = (int) $m[1] * match (strtolower($m[2])) {
            'k' => 1024,
            'm' => 1024 * 1024,
            'g' => 1024 * 1024 * 1024,
            default => 1,
        };

        return $bytes === 0 ? null : $bytes;
    }

    public static function format(?int $bytes): string
    {
        if ($bytes === null) {
            return 'unlimited (0)';
        }
        if ($bytes % (1024 * 1024) === 0) {
            return ($bytes / (1024 * 1024)).'m';
        }
        if ($bytes % 1024 === 0) {
            return ($bytes / 1024).'k';
        }

        return (string) $bytes;
    }

    private static function enough(?int $limit, int $minimum): bool
    {
        return $limit === null || $limit >= $minimum;
    }

    /**
     * @param  list<int|null>  $limits
     * @return int|null|false false when there is none; null = unlimited
     */
    private static function strictest(array $limits): int|null|false
    {
        if ($limits === []) {
            return false;
        }
        $bounded = array_filter($limits, fn ($l) => $l !== null);

        return $bounded === [] ? null : min($bounded);
    }

    /** @param array{name: string, args: list<string>} $node */
    private static function size(array $node): ?int
    {
        if (count($node['args']) !== 1) {
            throw new \InvalidArgumentException('client_max_body_size must have exactly one value');
        }

        return self::parseSize($node['args'][0]);
    }

    /**
     * @param  list<string>  $names
     */
    private static function matches(array $names, string $host): bool
    {
        foreach ($names as $name) {
            $name = strtolower($name);
            if ($name === $host || ($name !== '' && $name[0] === '.' && ($host === substr($name, 1) || str_ends_with($host, $name)))) {
                return true;
            }
        }

        return false;
    }

    /** @param list<array{name: string, args: list<string>, children: array|null, file: string}> $children */
    private static function isTls(array $children): bool
    {
        foreach ($children as $node) {
            if ($node['name'] !== 'listen') {
                continue;
            }
            foreach ($node['args'] as $arg) {
                if ($arg === 'ssl' || $arg === 'quic' || preg_match('/(^|:)443$/', $arg)) {
                    return true;
                }
            }
        }

        return false;
    }

    /** @return list<string> */
    private static function serverNames(array $children): array
    {
        $names = [];
        foreach ($children as $node) {
            if ($node['name'] === 'server_name') {
                array_push($names, ...$node['args']);
            }
        }

        return $names;
    }

    /** @return \Generator<array{0: string, 1: int|null}> */
    private static function locationLimits(array $children, string $prefix = ''): \Generator
    {
        foreach ($children as $node) {
            if ($node['children'] === null) {
                continue;
            }
            $label = $node['name'] === 'location' ? trim($prefix.' '.implode(' ', $node['args'])) : $prefix;
            foreach ($node['children'] as $child) {
                if ($child['name'] === self::DIRECTIVE && $child['children'] === null) {
                    yield [$label === '' ? $node['name'] : $label, self::size($child)];
                }
            }
            yield from self::locationLimits($node['children'], $label);
        }
    }

    /** All http server blocks, wherever the dump placed them (skips stream/mail). */
    private static function servers(array $nodes): \Generator
    {
        foreach ($nodes as $node) {
            if ($node['children'] === null || in_array($node['name'], ['stream', 'mail'], true)) {
                continue;
            }
            if ($node['name'] === 'server') {
                yield $node;

                continue;
            }
            yield from self::servers($node['children']);
        }
    }

    /** client_max_body_size directives that are not inside a server block. */
    private static function outsideServers(array $nodes): \Generator
    {
        foreach ($nodes as $node) {
            if ($node['children'] === null) {
                if ($node['name'] === self::DIRECTIVE) {
                    yield $node;
                }

                continue;
            }
            if (in_array($node['name'], ['server', 'stream', 'mail'], true)) {
                continue;
            }
            yield from self::outsideServers($node['children']);
        }
    }

    /**
     * @return list<array{0: string, 1: string}> [type, value] with type word|{|}|;|file
     */
    private static function tokens(string $text): array
    {
        $tokens = [];
        $len = strlen($text);
        $i = 0;
        $lineStart = true;

        while ($i < $len) {
            $c = $text[$i];
            if ($c === "\n") {
                $lineStart = true;
                $i++;

                continue;
            }
            if (ctype_space($c)) {
                $i++;

                continue;
            }
            if ($c === '#') {
                $end = strpos($text, "\n", $i);
                $comment = substr($text, $i, $end === false ? null : $end - $i);
                // `nginx -T` separates files with "# configuration file /path:".
                if ($lineStart && preg_match('/^# configuration file (\S+):\s*$/', $comment, $m)) {
                    $tokens[] = ['file', $m[1]];
                }
                $i = $end === false ? $len : $end;

                continue;
            }
            $lineStart = false;
            if ($c === '{' || $c === '}' || $c === ';') {
                $tokens[] = [$c, $c];
                $i++;

                continue;
            }
            if ($c === '"' || $c === "'") {
                $value = '';
                $i++;
                while ($i < $len && $text[$i] !== $c) {
                    if ($text[$i] === '\\' && $i + 1 < $len) {
                        $i++;
                    }
                    $value .= $text[$i++];
                }
                if ($i >= $len) {
                    throw new \InvalidArgumentException('unterminated quoted string in the nginx configuration');
                }
                $i++;
                $tokens[] = ['word', $value];

                continue;
            }
            $start = $i;
            while ($i < $len && ! ctype_space($text[$i]) && ! in_array($text[$i], ['{', '}', ';'], true)) {
                if ($text[$i] === '\\' && $i + 1 < $len) {
                    $i++;
                }
                $i++;
            }
            $tokens[] = ['word', substr($text, $start, $i - $start)];
        }

        return $tokens;
    }

    /**
     * @param  list<array{0: string, 1: string}>  $tokens
     * @return list<array{name: string, args: list<string>, children: array|null, file: string}>
     */
    private static function parse(array $tokens): array
    {
        $position = 0;
        $file = '(stdin)';

        return self::block($tokens, $position, $file, false);
    }

    /**
     * @param  list<array{0: string, 1: string}>  $tokens
     * @return list<array{name: string, args: list<string>, children: array|null, file: string}>
     */
    private static function block(array $tokens, int &$position, string &$file, bool $nested): array
    {
        $nodes = [];
        $words = [];

        while ($position < count($tokens)) {
            [$type, $value] = $tokens[$position++];

            if ($type === 'file') {
                if ($nested || $words !== []) {
                    throw new \InvalidArgumentException('unbalanced braces in the nginx configuration');
                }
                $file = $value;
            } elseif ($type === 'word') {
                $words[] = $value;
            } elseif ($type === ';') {
                if ($words !== []) {
                    $nodes[] = ['name' => $words[0], 'args' => array_slice($words, 1), 'children' => null, 'file' => $file];
                    $words = [];
                }
            } elseif ($type === '{') {
                if ($words === []) {
                    throw new \InvalidArgumentException('block without a name in the nginx configuration');
                }
                $blockFile = $file;
                $children = self::block($tokens, $position, $file, true);
                $nodes[] = ['name' => $words[0], 'args' => array_slice($words, 1), 'children' => $children, 'file' => $blockFile];
                $words = [];
            } else { // '}'
                if (! $nested || $words !== []) {
                    throw new \InvalidArgumentException('unbalanced braces in the nginx configuration');
                }

                return $nodes;
            }
        }

        if ($nested || $words !== []) {
            throw new \InvalidArgumentException('unbalanced braces in the nginx configuration');
        }

        return $nodes;
    }
}
