<?php

namespace Tests\Unit\Platform;

use App\Platform\DisasterRecovery\ReleaseIdentity;
use PHPUnit\Framework\TestCase;

final class ReleaseIdentityTest extends TestCase
{
    private const SHA = '0123456789abcdef0123456789abcdef01234567';

    public function test_explicit_value_wins_and_is_normalised(): void
    {
        $this->assertSame(self::SHA, ReleaseIdentity::detect(strtoupper(self::SHA), sys_get_temp_dir()));
    }

    public function test_release_directory_name_is_used_when_nothing_is_configured(): void
    {
        $dir = sys_get_temp_dir().'/'.self::SHA;
        @mkdir($dir);
        try {
            $this->assertSame(self::SHA, ReleaseIdentity::detect(null, $dir));
            $this->assertSame(self::SHA, ReleaseIdentity::detect('not-a-sha', $dir));
        } finally {
            @rmdir($dir);
        }
    }

    public function test_unknown_layouts_and_bad_values_give_null(): void
    {
        $this->assertNull(ReleaseIdentity::detect(null, sys_get_temp_dir()));
        $this->assertNull(ReleaseIdentity::detect('xyz', '/definitely/not/there'));
        $this->assertNull(ReleaseIdentity::detect(substr(self::SHA, 1), sys_get_temp_dir()));
    }
}
