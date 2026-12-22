<?php

namespace App\Privacy;

use Illuminate\Support\Str;

/** Creates a non-reversible replacement address for a future approved anonymization workflow. */
final class NonDeliverableIdentity
{
    /** Reserved (RFC 2606): never resolves, so nothing can be delivered to it. */
    public const DOMAIN = 'privacy.invalid';

    public static function email(): string
    {
        return 'deleted+'.Str::uuid().'@'.self::DOMAIN;
    }

    /** Stable restore-safe alias derived only from the opaque customer UUID, never from the prior address. */
    public static function forSubject(string $customerUuid): string
    {
        if (! Str::isUuid($customerUuid)) {
            throw new \InvalidArgumentException('A valid opaque customer UUID is required.');
        }

        return 'deleted+'.str_replace('-', '', strtolower($customerUuid)).'@'.self::DOMAIN;
    }
}
