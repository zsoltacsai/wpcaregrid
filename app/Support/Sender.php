<?php

namespace App\Support;

/** Who a request comes from, for rate limits. One IPv6 customer usually holds a whole /64, so that is the sender there. */
final class Sender
{
    public static function key(?string $ip): string
    {
        $address = @inet_pton((string) $ip);

        return $address !== false && strlen($address) === 16 ? bin2hex(substr($address, 0, 8)) : (string) $ip;
    }
}
