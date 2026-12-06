<?php

namespace Tests\Feature\Deployment;

use App\Deployment\NginxUploadLimit;
use Illuminate\Support\Facades\Artisan;
use Tests\TestCase;

/**
 * Host-readiness check for the nginx body-size limit that Connector backup chunk PUTs
 * need. The first production backup failed with 413 because the vhost had nginx's 1m
 * default and the attempted fix sat inside `location = /index.php` (no effect).
 */
class NginxUploadLimitTest extends TestCase
{
    /** @var list<string> */
    private array $files = [];

    protected function tearDown(): void
    {
        foreach ($this->files as $file) {
            @unlink($file);
        }

        parent::tearDown();
    }

    public function test_minimum_is_the_configured_chunk_size_plus_headroom(): void
    {
        $this->assertSame(8 * 1024 * 1024, (int) config('backup.upload.max_chunk_size'));
        $this->assertSame(9 * 1024 * 1024, NginxUploadLimit::minimumBytes());

        config(['backup.upload.max_chunk_size' => 12 * 1024 * 1024]);
        $this->assertSame(13 * 1024 * 1024, NginxUploadLimit::minimumBytes());
        $this->assertGreaterThanOrEqual(NginxUploadLimit::minimumBytes(), NginxUploadLimit::RECOMMENDED_BYTES);
    }

    public function test_server_level_limit_like_production_passes_with_a_recommendation_note(): void
    {
        [$code, $output] = $this->runCheck($this->dump(server: 'client_max_body_size 9m;'));

        $this->assertSame(0, $code);
        $this->assertStringContainsString('minimum 9m (backup chunk 8m + 1m headroom), recommended 16m', $output);
        $this->assertStringContainsString('OK    /etc/nginx/sites-enabled/wpcaregrid-production  wpcaregrid.com www.wpcaregrid.com  9m (server block)', $output);
        $this->assertStringContainsString('below the recommended 16m (accepted)', $output);
        $this->assertStringEndsWith("NGINX_UPLOAD_LIMIT=PASS\n", $output);
    }

    public function test_limit_inside_the_index_php_location_only_fails(): void
    {
        [$code, $output] = $this->runCheck($this->dump(indexPhp: 'client_max_body_size 9m;'));

        $this->assertSame(1, $code);
        $this->assertStringContainsString('1m (nginx default, no directive)', $output);
        $this->assertStringContainsString('server-level limit 1m is below the minimum 9m', $output);
        $this->assertStringEndsWith("NGINX_UPLOAD_LIMIT=FAIL\n", $output);
    }

    public function test_missing_directive_fails_with_the_nginx_default(): void
    {
        $report = NginxUploadLimit::check($this->dump(), 'wpcaregrid.com');

        $this->assertFalse($report['pass']);
        $this->assertSame(NginxUploadLimit::NGINX_DEFAULT_BYTES, $report['servers'][0]['limit']);
    }

    public function test_server_level_limit_below_the_minimum_fails(): void
    {
        $report = NginxUploadLimit::check($this->dump(server: 'client_max_body_size 8m;'), 'wpcaregrid.com');

        $this->assertFalse($report['pass']);
        $this->assertSame(['server-level limit 8m is below the minimum 9m'], $report['servers'][0]['problems']);
    }

    public function test_http_level_limit_is_inherited(): void
    {
        $report = NginxUploadLimit::check($this->dump(http: 'client_max_body_size 16m;'), 'wpcaregrid.com');

        $this->assertTrue($report['pass']);
        $this->assertSame('http block', $report['servers'][0]['source']);
        $this->assertSame(16 * 1024 * 1024, $report['servers'][0]['limit']);
    }

    public function test_server_value_overrides_a_larger_http_value(): void
    {
        $report = NginxUploadLimit::check($this->dump(http: 'client_max_body_size 64m;', server: 'client_max_body_size 2m;'), 'wpcaregrid.com');

        $this->assertFalse($report['pass']);
        $this->assertSame(2 * 1024 * 1024, $report['servers'][0]['limit']);
    }

    public function test_a_location_that_lowers_the_limit_fails(): void
    {
        $report = NginxUploadLimit::check($this->dump(server: 'client_max_body_size 16m;', root: 'client_max_body_size 1m;'), 'wpcaregrid.com');

        $this->assertFalse($report['pass']);
        $this->assertSame(['location / lowers the limit to 1m'], $report['servers'][0]['problems']);
    }

    public function test_a_larger_location_limit_is_fine(): void
    {
        $report = NginxUploadLimit::check($this->dump(server: 'client_max_body_size 9m;', indexPhp: 'client_max_body_size 32m;'), 'wpcaregrid.com');

        $this->assertTrue($report['pass']);
    }

    public function test_zero_means_unlimited_and_passes(): void
    {
        $report = NginxUploadLimit::check($this->dump(server: 'client_max_body_size 0;'), 'wpcaregrid.com');

        $this->assertTrue($report['pass']);
        $this->assertNull($report['servers'][0]['limit']);
    }

    public function test_every_https_server_block_of_the_host_is_checked(): void
    {
        $dump = $this->dump(server: 'client_max_body_size 16m;')."\n".<<<'NGINX'
            # configuration file /etc/nginx/sites-enabled/duplicate:
            server {
                listen [::]:443 ssl;
                server_name wpcaregrid.com;
            }
            NGINX;

        $report = NginxUploadLimit::check($dump, 'wpcaregrid.com');

        $this->assertFalse($report['pass']);
        $this->assertCount(2, $report['servers']);
        $this->assertSame('/etc/nginx/sites-enabled/duplicate', $report['servers'][1]['file']);
    }

    public function test_plain_http_redirect_block_alone_is_not_enough(): void
    {
        $dump = <<<'NGINX'
            # configuration file /etc/nginx/nginx.conf:
            http { include /etc/nginx/sites-enabled/*; }
            # configuration file /etc/nginx/sites-enabled/redirect:
            server { listen 80; server_name wpcaregrid.com; client_max_body_size 16m; return 301 https://$host$request_uri; }
            NGINX;

        [$code, $output] = $this->runCheck($dump);

        $this->assertSame(1, $code);
        $this->assertStringContainsString('FAIL  no HTTPS server block with server_name wpcaregrid.com found', $output);
    }

    public function test_another_hosts_limit_does_not_count(): void
    {
        $dump = $this->dump()."\n".<<<'NGINX'
            # configuration file /etc/nginx/sites-enabled/other:
            server { listen 443 ssl; server_name staging.wpcaregrid.com; client_max_body_size 16m; }
            NGINX;

        $this->assertFalse(NginxUploadLimit::check($dump, 'wpcaregrid.com')['pass']);
        $this->assertTrue(NginxUploadLimit::check($dump, 'staging.wpcaregrid.com')['pass']);
    }

    public function test_stream_servers_and_their_directives_are_ignored(): void
    {
        $dump = $this->dump(server: 'client_max_body_size 9m;')."\n".<<<'NGINX'
            # configuration file /etc/nginx/modules-enabled/stream.conf:
            stream { server { listen 443 ssl; server_name wpcaregrid.com; } }
            NGINX;

        $report = NginxUploadLimit::check($dump, 'wpcaregrid.com');

        $this->assertTrue($report['pass']);
        $this->assertCount(1, $report['servers']);
    }

    public function test_host_defaults_to_app_url(): void
    {
        config(['app.url' => 'https://staging.wpcaregrid.com']);
        $dump = <<<'NGINX'
            server { listen 443 ssl http2; server_name staging.wpcaregrid.com; client_max_body_size 16m; }
            NGINX;

        [$code, $output] = $this->runCheck($dump, host: null);

        $this->assertSame(0, $code);
        $this->assertStringContainsString('Host staging.wpcaregrid.com:', $output);
        $this->assertStringNotContainsString('below the recommended', $output);
    }

    public function test_malformed_dumps_and_values_fail_closed(): void
    {
        $this->assertFalse(NginxUploadLimit::check('server { listen 443 ssl; server_name wpcaregrid.com; client_max_body_size 16m;', 'wpcaregrid.com')['pass']);
        $this->assertFalse(NginxUploadLimit::check('server { listen 443 ssl; server_name wpcaregrid.com; client_max_body_size 16 m; }', 'wpcaregrid.com')['pass']);
        $this->assertFalse(NginxUploadLimit::check('server { listen 443 ssl; server_name wpcaregrid.com; client_max_body_size 16t; }', 'wpcaregrid.com')['pass']);
        $this->assertFalse(NginxUploadLimit::check('}', 'wpcaregrid.com')['pass']);
    }

    public function test_missing_or_empty_dump_fails(): void
    {
        $this->assertSame(1, Artisan::call('system:nginx-upload-limit', ['dump' => '/nonexistent/nginx-T.txt', '--host' => 'wpcaregrid.com']));
        $this->assertStringContainsString('NGINX_UPLOAD_LIMIT=FAIL', Artisan::output());

        [$code] = $this->runCheck("   \n");
        $this->assertSame(1, $code);
    }

    public function test_output_never_contains_other_configuration_values(): void
    {
        $dump = $this->dump(server: "client_max_body_size 9m;\n    fastcgi_param APP_KEY \"base64:do-not-print\";\n    auth_basic_user_file /etc/nginx/secret-htpasswd;");

        [, $output] = $this->runCheck($dump);

        $this->assertStringNotContainsString('do-not-print', $output);
        $this->assertStringNotContainsString('htpasswd', $output);
        $this->assertStringNotContainsString('fullchain', $output);
    }

    public function test_size_syntax(): void
    {
        $this->assertSame(9 * 1024 * 1024, NginxUploadLimit::parseSize('9m'));
        $this->assertSame(9 * 1024 * 1024, NginxUploadLimit::parseSize('9M'));
        $this->assertSame(9216 * 1024, NginxUploadLimit::parseSize('9216k'));
        $this->assertSame(1024 * 1024 * 1024, NginxUploadLimit::parseSize('1g'));
        $this->assertSame(9437184, NginxUploadLimit::parseSize('9437184'));
        $this->assertNull(NginxUploadLimit::parseSize('0'));
        $this->assertSame('9m', NginxUploadLimit::format(9 * 1024 * 1024));
        $this->assertSame('1536k', NginxUploadLimit::format(1536 * 1024));
    }

    /** The documented vhost for new hosts and staging must satisfy the same check. */
    public function test_documented_vhost_template_passes_and_uses_the_recommended_value(): void
    {
        $doc = (string) file_get_contents(base_path('docs/DEPLOYMENT.md'));
        $this->assertSame(1, preg_match('/## Web server.*?```nginx\n(.*?)```/s', $doc, $m));
        $template = $m[1];

        $report = NginxUploadLimit::check($template, 'app.example.com');
        $this->assertTrue($report['pass'], 'docs/DEPLOYMENT.md vhost must pass system:nginx-upload-limit');
        $this->assertSame(NginxUploadLimit::RECOMMENDED_BYTES, $report['servers'][0]['limit']);
        $this->assertSame('server block', $report['servers'][0]['source']);

        // Staging reuses the same server block with its own server_name.
        $staging = str_replace('app.example.com', 'staging.wpcaregrid.com', $template);
        $this->assertTrue(NginxUploadLimit::check($staging, 'staging.wpcaregrid.com')['pass']);
        $this->assertStringContainsString('system:nginx-upload-limit', $doc);
    }

    private function dump(string $http = '', string $server = '', string $root = '', string $indexPhp = ''): string
    {
        return <<<NGINX
            # configuration file /etc/nginx/nginx.conf:
            user www-data;
            events { worker_connections 768; }
            http {
                sendfile on;
                {$http}
                include /etc/nginx/sites-enabled/*;
            }

            # configuration file /etc/nginx/sites-enabled/wpcaregrid-production:
            server {
                listen 80;
                server_name wpcaregrid.com www.wpcaregrid.com;
                return 301 https://\$host\$request_uri;
            }
            server {
                listen 443 ssl http2;
                server_name wpcaregrid.com www.wpcaregrid.com;
                root /var/www/wpcaregrid-production/current/public;
                ssl_certificate /etc/letsencrypt/live/wpcaregrid.com/fullchain.pem;
                {$server}
                location / {
                    {$root}
                    try_files \$uri \$uri/ /index.php?\$query_string;
                }
                location = /index.php {
                    {$indexPhp}
                    fastcgi_pass unix:/run/php/wpcaregrid-production-php8.5-fpm.sock;
                    include fastcgi_params; # "quoted ; text" in a comment
                }
                location ~ /\.(?!well-known) { deny all; }
            }
            NGINX;
    }

    /** @return array{0: int, 1: string} */
    private function runCheck(string $dump, ?string $host = 'wpcaregrid.com'): array
    {
        $file = tempnam(sys_get_temp_dir(), 'nginx-T-');
        $this->files[] = $file;
        file_put_contents($file, $dump);

        $arguments = ['dump' => $file];
        if ($host !== null) {
            $arguments['--host'] = $host;
        }
        $code = Artisan::call('system:nginx-upload-limit', $arguments);

        return [$code, Artisan::output()];
    }
}
