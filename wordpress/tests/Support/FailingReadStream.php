<?php

namespace WPCareGrid\Connector\Tests\Support;

/** Deterministic open/read failures, including when tests run as root. */
final class FailingReadStream
{
    public $context;

    private bool $failed = false;

    public function stream_open($path, $mode, $options, &$opened_path): bool
    {
        return ! str_ends_with($path, '/open');
    }

    public function stream_read($count): false
    {
        $this->failed = true;

        return false;
    }

    public function stream_eof(): bool
    {
        return $this->failed;
    }

    public function stream_stat(): array
    {
        return $this->url_stat('', 0);
    }

    public function url_stat($path, $flags): array
    {
        $stat = stat(__FILE__);
        $stat['size'] = $stat[7] = 19;

        return $stat;
    }
}
