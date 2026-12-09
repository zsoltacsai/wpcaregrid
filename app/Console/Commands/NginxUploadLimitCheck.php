<?php

namespace App\Console\Commands;

use App\Deployment\NginxUploadLimit;
use Illuminate\Console\Command;

/**
 * Host-readiness check: does the nginx HTTPS server block accept Connector backup chunks?
 *
 *   sudo nginx -T 2>/dev/null | php artisan system:nginx-upload-limit -
 *   php artisan system:nginx-upload-limit /path/to/nginx-T.txt --host=staging.wpcaregrid.com
 *
 * Read-only. Prints server names, file names and sizes only. Last line:
 *   NGINX_UPLOAD_LIMIT=PASS   exit 0
 *   NGINX_UPLOAD_LIMIT=FAIL   exit 1
 */
class NginxUploadLimitCheck extends Command
{
    protected $signature = 'system:nginx-upload-limit
        {dump : Output of `nginx -T` (a file path, or - for standard input)}
        {--host= : Server name to check (default: the host of APP_URL)}';

    protected $description = 'Check that nginx accepts Connector backup chunks (server-level client_max_body_size)';

    public function handle(): int
    {
        $host = (string) ($this->option('host') ?: parse_url((string) config('app.url'), PHP_URL_HOST));
        if ($host === '') {
            $this->error('No host: pass --host or set APP_URL.');

            return $this->result(false);
        }

        $dump = $this->readDump((string) $this->argument('dump'));
        if ($dump === null) {
            return $this->result(false);
        }

        $report = NginxUploadLimit::check($dump, $host);
        $chunk = (int) config('backup.upload.max_chunk_size');

        $this->line(sprintf(
            'Host %s: minimum %s (backup chunk %s + %s headroom), recommended %s.',
            $host,
            NginxUploadLimit::format($report['minimum']),
            NginxUploadLimit::format($chunk),
            NginxUploadLimit::format(NginxUploadLimit::HEADROOM_BYTES),
            NginxUploadLimit::format($report['recommended']),
        ));

        foreach ($report['servers'] as $server) {
            $this->line(sprintf(
                '%s  %s  %s  %s (%s)',
                $server['ok'] ? 'OK  ' : 'FAIL',
                $server['file'],
                implode(' ', $server['names']),
                NginxUploadLimit::format($server['limit']),
                $server['source'],
            ));
            foreach ($server['problems'] as $problem) {
                $this->line('      '.$problem);
            }
            if ($server['ok'] && $server['limit'] !== null && $server['limit'] < $report['recommended']) {
                $this->line('      below the recommended '.NginxUploadLimit::format($report['recommended']).' (accepted)');
            }
        }

        foreach ($report['problems'] as $problem) {
            $this->line('FAIL  '.$problem);
        }

        return $this->result($report['pass']);
    }

    private function readDump(string $source): ?string
    {
        $path = $source === '-' ? 'php://stdin' : $source;
        if ($source !== '-' && ! is_file($source)) {
            $this->error('The nginx dump file does not exist.');

            return null;
        }

        $dump = @file_get_contents($path, false, null, 0, 8 * 1024 * 1024);
        if ($dump === false || trim($dump) === '') {
            $this->error('The nginx dump is empty or unreadable. Run `sudo nginx -T` and pass its output.');

            return null;
        }

        return $dump;
    }

    private function result(bool $pass): int
    {
        $this->line('NGINX_UPLOAD_LIMIT='.($pass ? 'PASS' : 'FAIL'));

        return $pass ? self::SUCCESS : self::FAILURE;
    }
}
