<?php

namespace Tests\Unit\Monitoring;

use App\Monitoring\PublicAddressLookup;
use App\Monitoring\PublicOrigin;
use App\Monitoring\SafeRedirect;
use GuzzleHttp\Psr7\Uri;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\TestCase;

final class PublicOriginTest extends TestCase
{
    #[DataProvider('privateAddresses')]
    public function test_private_and_special_addresses_are_rejected(string $ip): void
    {
        $this->assertFalse(PublicOrigin::isPublicAddress($ip));
    }

    public static function privateAddresses(): array
    {
        return [
            ['127.0.0.1'], ['10.1.2.3'], ['172.20.0.1'], ['192.168.1.1'],
            ['169.254.169.254'], ['100.64.0.1'], ['::1'], ['fc00::1'],
            ['fe80::1'], ['ff02::1'], ['::ffff:127.0.0.1'], ['2001:db8::1'],
        ];
    }

    public function test_public_ip_is_accepted(): void
    {
        $this->assertTrue(PublicOrigin::isPublicAddress('1.1.1.1'));
        $this->assertTrue(PublicOrigin::isPublicAddress('2606:4700:4700::1111'));
    }

    public function test_redirect_to_a_different_host_is_rejected_before_resolution(): void
    {
        $this->expectException(\DomainException::class);
        $this->expectExceptionMessage('monitoring.redirect_refused');
        SafeRedirect::resolve(new Uri('https://example.com/'), 'https://127.0.0.1/admin', 'example.com');
    }

    public function test_redirect_to_local_ipv6_is_rejected(): void
    {
        $this->expectException(\DomainException::class);
        SafeRedirect::resolve(new Uri('https://example.com/'), 'https://[::1]/', 'example.com');
    }

    public function test_the_www_and_apex_twins_of_the_registered_host_are_followed_but_no_other_host(): void
    {
        $lookup = new class implements PublicAddressLookup
        {
            public function addresses(string $host): array
            {
                return ['93.184.216.34'];
            }
        };
        [$target] = SafeRedirect::resolve(new Uri('https://example.com/hu/'), 'https://www.example.com/hu/', 'example.com', $lookup);
        $this->assertSame('www.example.com', $target->getHost());
        [$target] = SafeRedirect::resolve(new Uri('https://www.example.com/'), 'https://example.com/', 'www.example.com', $lookup);
        $this->assertSame('example.com', $target->getHost());
        foreach (['https://evil-example.com/', 'https://www.example.com.evil.net/', 'https://sub.example.com/', 'https://www.other.com/'] as $location) {
            try {
                SafeRedirect::resolve(new Uri('https://example.com/'), $location, 'example.com', $lookup);
                $this->fail($location.' must be refused');
            } catch (\DomainException $e) {
                $this->assertSame('monitoring.redirect_refused', $e->getMessage());
            }
        }
    }
}
