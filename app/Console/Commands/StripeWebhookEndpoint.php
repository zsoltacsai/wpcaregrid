<?php

namespace App\Console\Commands;

use App\Billing\WebhookEndpoints\RemoteWebhookEndpoint;
use App\Billing\WebhookEndpoints\StripeWebhookEndpointGateway;
use App\Billing\WebhookEndpoints\WebhookEndpointException;
use App\Billing\WebhookEndpoints\WebhookEndpointPlan;
use App\Owner\IntegrationCredentials;
use App\Pricing\StripeCatalogue\CatalogueGuard;
use App\Pricing\StripeCatalogue\StripeMode;
use Illuminate\Console\Command;

/**
 * Compares the events of this application's Stripe webhook endpoint with the one list in code
 * (App\Checkout\StripeWebhookEvents). Read-only by default; --apply sets enabled_events on the one
 * matching endpoint. It never creates or deletes an endpoint, never reads or changes the signing
 * secret and never prints a key. Needs a key with Webhook Endpoints read (and write for --apply).
 */
class StripeWebhookEndpoint extends Command
{
    protected $signature = 'stripe:webhook-endpoint
        {--url= : Endpoint URL to look for (default: APP_URL + the webhook route)}
        {--apply : Set the endpoint\'s enabled events to the planned list}
        {--force : Skip the confirmation question (test mode only)}
        {--confirm-live : Required for any live-mode run; the live apply is an Owner decision}';

    protected $description = 'Compare (and with --apply update) the Stripe webhook endpoint events with the code';

    public function handle(IntegrationCredentials $credentials, CatalogueGuard $guard): int
    {
        $secret = config('services.stripe.webhook_admin_key');
        if (! is_string($secret) || $secret === '') {
            $secret = $credentials->resolve('stripe_secret');
        }
        if (! is_string($secret) || $secret === '') {
            return $this->refuse('STRIPE_SECRET (or STRIPE_WEBHOOK_ADMIN_KEY) is not set.');
        }

        $mode = StripeMode::fromKey($secret);
        if ($mode === null) {
            return $this->refuse('The Stripe key declares neither test nor live mode.');
        }
        if ($mode->value !== (string) config('services.stripe.mode')) {
            return $this->refuse("The key is a {$mode->value} key but STRIPE_MODE is ".(string) config('services.stripe.mode').'.');
        }
        if ($mode === StripeMode::Live) {
            if ($guard->isStaging()) {
                return $this->refuse('A live key is refused on a staging stack.');
            }
            if (! (bool) config('services.stripe.allow_live_mode')) {
                return $this->refuse('Live mode needs STRIPE_ALLOW_LIVE_MODE=true.');
            }
            if (! $this->option('confirm-live')) {
                return $this->refuse('Live mode needs --confirm-live. Changing the live endpoint is an Owner decision.');
            }
        }

        $expectedUrl = $this->expectedUrl();
        if ($expectedUrl === null) {
            return $this->refuse('The endpoint URL is not a valid http(s) URL.');
        }
        if ($mode === StripeMode::Live && ! str_starts_with($expectedUrl, 'https://')) {
            return $this->refuse('A live endpoint must use HTTPS.');
        }

        $applying = false;
        $gateway = app()->make(StripeWebhookEndpointGateway::class, ['secret' => $secret]);

        try {
            $endpoints = $gateway->endpoints();
            $matches = array_values(array_filter($endpoints, fn (RemoteWebhookEndpoint $e) => $this->normalise($e->url) === $expectedUrl));

            if (count($matches) !== 1) {
                return $this->refuse(count($matches) === 0
                    ? "No Stripe {$mode->value}-mode webhook endpoint has the URL {$expectedUrl} (".count($endpoints).' endpoint(s) checked). Nothing is created; pass --url if the URL differs.'
                    : count($matches)." Stripe webhook endpoints have the URL {$expectedUrl}; refusing to choose one.");
            }

            $endpoint = $matches[0];
            if ($endpoint->livemode !== ($mode === StripeMode::Live)) {
                return $this->refuse('The endpoint\'s livemode does not match the key\'s mode.');
            }

            $plan = WebhookEndpointPlan::for($endpoint);
            $this->report($endpoint, $plan, $expectedUrl);

            if (! $this->option('apply')) {
                return $plan->inSync() ? self::SUCCESS : self::FAILURE;
            }

            if ($plan->inSync()) {
                $this->info('Nothing to change.');

                return self::SUCCESS;
            }
            if (! $this->confirmed($mode)) {
                return self::FAILURE;
            }

            $applying = true;
            $updated = $gateway->setEnabledEvents($endpoint->id, $plan->planned);
            $after = WebhookEndpointPlan::for($updated);
            if ($after->missing !== []) {
                return $this->refuse('Stripe did not accept the planned events: still missing '.implode(', ', $after->missing).'.');
            }
            $this->info('Updated. Enabled events: '.count($updated->enabledEvents).'. The signing secret is unchanged.');

            return self::SUCCESS;
        } catch (WebhookEndpointException $e) {
            return $this->refuse($this->describe($e->reason).($applying ? ' The endpoint state is unknown: re-run the check (without --apply) before doing anything else.' : ''));
        }
    }

    private function confirmed(StripeMode $mode): bool
    {
        if ($mode === StripeMode::Test && $this->option('force')) {
            return true;
        }
        if (! $this->input->isInteractive()) {
            $this->error($mode === StripeMode::Live ? 'A live apply needs an interactive confirmation.' : 'Non-interactive apply needs --force (test mode only).');

            return false;
        }
        if (! $this->confirm("Apply this change to the {$mode->value}-mode Stripe endpoint?", false)) {
            $this->line('Not applied.');

            return false;
        }

        return true;
    }

    private function report(RemoteWebhookEndpoint $endpoint, WebhookEndpointPlan $plan, string $url): void
    {
        $this->line("Endpoint {$endpoint->id}  {$url}");
        $this->line("  status: {$endpoint->status}   api_version: ".($endpoint->apiVersion ?? 'default').'   livemode: '.($endpoint->livemode ? 'true' : 'false'));
        $this->line('  enabled events: '.count($endpoint->enabledEvents).'   planned: '.count($plan->planned));
        $wildcard = in_array('*', $endpoint->enabledEvents, true);
        if ($wildcard) {
            $this->warn('  The endpoint subscribes to all events (*); --apply replaces it with the explicit list of '.count($plan->planned).' events.');
        }
        foreach ($wildcard ? [] : $plan->missing as $event) {
            $this->line("  + {$event}  (missing)");
        }
        foreach (array_diff($plan->surplus, ['*']) as $event) {
            $this->line("  - {$event}  (surplus)");
        }
        $configured = (string) config('services.stripe.api_version');
        if ($endpoint->apiVersion === null) {
            $this->warn("  The endpoint uses the account's default API version, not {$configured}; the version cannot be changed on an existing endpoint.");
        } elseif ($endpoint->apiVersion !== $configured) {
            $this->warn("  The endpoint's API version differs from the application's ({$configured}); the version cannot be changed on an existing endpoint. Not changed.");
        }
        if ($endpoint->status !== 'enabled') {
            $this->warn('  The endpoint is not enabled; this command does not change that.');
        }
        $this->line($plan->inSync() ? '  In sync.' : '  Differs from the code.');
    }

    private function expectedUrl(): ?string
    {
        $given = $this->option('url');
        $url = is_string($given) && $given !== '' ? $given : rtrim((string) config('app.url'), '/').route('stripe.webhook', [], false);

        return $this->normalise($url);
    }

    private function normalise(string $url): ?string
    {
        $parts = parse_url(trim($url));
        // Only scheme, host, port and path take part; a URL with a query, fragment or credentials never matches.
        if (! is_array($parts) || ! in_array(strtolower($parts['scheme'] ?? ''), ['http', 'https'], true) || empty($parts['host'])
            || isset($parts['query']) || isset($parts['fragment']) || isset($parts['user']) || isset($parts['pass'])) {
            return null;
        }

        return strtolower($parts['scheme']).'://'.strtolower($parts['host']).(isset($parts['port']) ? ':'.$parts['port'] : '').rtrim($parts['path'] ?? '', '/');
    }

    private function describe(string $reason): string
    {
        return match ($reason) {
            'authentication' => 'Stripe rejected the key.',
            'permission' => 'The key lacks permission: it needs Webhook Endpoints read (and write for --apply).',
            'rate_limited' => 'Stripe rate limit; try again shortly.',
            'api_connection' => 'Could not reach Stripe.',
            'unexpected_response' => 'Unexpected response from Stripe.',
            default => "Stripe request failed ({$reason}).",
        };
    }

    private function refuse(string $message): int
    {
        $this->error($message);

        return self::FAILURE;
    }
}
