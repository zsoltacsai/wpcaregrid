<?php

namespace App\Monitoring;

use GuzzleHttp\Psr7\Uri;
use GuzzleHttp\Psr7\UriResolver;

final class SafeRedirect
{
    public static function resolve(Uri $current, string $location, string $expectedHost, ?PublicAddressLookup $lookup = null): array
    {
        $target = UriResolver::resolve($current, new Uri($location));
        $targetHost = strtolower(rtrim($target->getHost(), '.'));
        if (! self::sameSite($targetHost, strtolower(rtrim($expectedHost, '.')))) {
            throw new \DomainException('monitoring.redirect_refused');
        }
        $origin = PublicOrigin::resolve((string) $target, $lookup);
        if (strtolower($current->getScheme()) === 'https' && $origin->scheme !== 'https') {
            throw new \DomainException('monitoring.redirect_refused');
        }

        return [$target, $origin];
    }

    /** The registered host, or only its own www/apex twin (the common canonical-host redirect). Never any other host. */
    private static function sameSite(string $target, string $expected): bool
    {
        if ($target === $expected) {
            return true;
        }
        $bare = static fn (string $host): string => str_starts_with($host, 'www.') ? substr($host, 4) : $host;

        return $bare($target) === $bare($expected) && $bare($expected) !== '' && str_contains($bare($expected), '.');
    }
}
