<?php

namespace App\Providers;

use App\AiProviders\GuzzleProviderHealthTransport;
use App\AiProviders\ProviderHealthTransport;
use App\AiProviders\ProviderRegistry;
use App\Backups\OperatorDownloads\OperatorBackupDownloads;
use App\Backups\Storage\StorageManager;
use App\Billing\InvoicePaymentReader;
use App\Billing\PaymentMethodPortalGateway;
use App\Billing\StripeApiInvoicePaymentReader;
use App\Billing\StripeApiSubscriptionReader;
use App\Billing\StripePaymentMethodPortalGateway;
use App\Billing\StripeSubscriptionManagementGateway;
use App\Billing\StripeSubscriptionReader;
use App\Billing\SubscriptionManagementGateway;
use App\Billing\WebhookEndpoints\StripeApiWebhookEndpointGateway;
use App\Billing\WebhookEndpoints\StripeWebhookEndpointGateway;
use App\Checkout\CheckoutGateway;
use App\Checkout\PromotionGateway;
use App\Checkout\StripeCheckoutGateway;
use App\Checkout\StripePromotionGateway;
use App\Content\ContentRepository;
use App\Invoicing\Providers\InvoiceProvider;
use App\Invoicing\Providers\InvoiceSubmissionProvider;
use App\Invoicing\Providers\SyntheticInvoiceTestProvider;
use App\Invoicing\Providers\SzamlazzAgentProvider;
use App\Invoicing\Providers\SzamlazzDryRunProvider;
use App\Invoicing\Providers\SzamlazzResponseParser;
use App\Models\User;
use App\Monitoring\PublicAddressLookup;
use App\Monitoring\SystemPublicAddressLookup;
use App\Notifications\Owner\Push\MinishlinkWebPushSender;
use App\Notifications\Owner\Push\WebPushSender;
use App\Offers\OfferPaymentGateway;
use App\Offers\StripeOfferPaymentGateway;
use App\Operator\Permission;
use App\Owner\IntegrationCredentials;
use App\Owner\OwnerAbility;
use App\Owner\OwnerSettings;
use App\Platform\DisasterRecovery\PlatformBackupS3BucketProbe;
use App\Platform\DisasterRecovery\PlatformBackupS3BucketProber;
use App\Pricing\PricingCatalog;
use App\Pricing\PricingOverrides;
use App\Privacy\ObjectStoragePrivacyTombstoneJournal;
use App\Privacy\PlatformBackupPrivacyTombstoneObjectStore;
use App\Privacy\PrivacyTombstoneJournal;
use App\Privacy\PrivacyTombstoneObjectStore;
use App\Release\MysqlStagingDatabaseProbe;
use App\Release\StagingDatabaseProbe;
use App\Release\StagingMailGuard;
use App\Security\EngineScanner;
use App\Security\SecurityScanner;
use App\Security\Vulnerabilities\NoVulnerabilitySource;
use App\Security\Vulnerabilities\VulnerabilitySource;
use App\Security\Vulnerabilities\WordfenceFeed;
use App\Tax\Vat\VatNumberProvider;
use App\Tax\Vat\ViesSoapProvider;
use GuzzleHttp\Client;
use Illuminate\Cache\RateLimiting\Limit;
use Illuminate\Http\Middleware\TrustProxies;
use Illuminate\Http\Request;
use Illuminate\Mail\Events\MessageSending;
use Illuminate\Support\Facades\Blade;
use Illuminate\Support\Facades\Event;
use Illuminate\Support\Facades\Gate;
use Illuminate\Support\Facades\RateLimiter;
use Illuminate\Support\Facades\Schema;
use Illuminate\Support\Facades\URL;
use Illuminate\Support\ServiceProvider;

class AppServiceProvider extends ServiceProvider
{
    /**
     * Register any application services.
     */
    public function register(): void
    {
        $this->app->bind(ProviderHealthTransport::class, fn ($app) => new GuzzleProviderHealthTransport(
            new Client,
            $app->make(ProviderRegistry::class),
        ));
        $this->app->bind(PrivacyTombstoneJournal::class, ObjectStoragePrivacyTombstoneJournal::class);
        $this->app->bind(PrivacyTombstoneObjectStore::class, PlatformBackupPrivacyTombstoneObjectStore::class);
        $this->app->bind(PlatformBackupS3BucketProber::class, PlatformBackupS3BucketProbe::class);
        $this->app->bind(WebPushSender::class, MinishlinkWebPushSender::class);
        $this->app->bind(PublicAddressLookup::class, SystemPublicAddressLookup::class);
        $this->app->bind(VatNumberProvider::class, ViesSoapProvider::class);
        $this->app->bind(StagingDatabaseProbe::class, MysqlStagingDatabaseProbe::class);
        $this->app->bind(InvoiceProvider::class, fn ($app) => new SzamlazzDryRunProvider($app->make(SzamlazzResponseParser::class)));
        $this->app->bind(InvoiceSubmissionProvider::class, SzamlazzAgentProvider::class);
        $this->app->bind(SyntheticInvoiceTestProvider::class, SzamlazzAgentProvider::class);

        // Published owner content, read once per request (cache cleared on publish).
        $this->app->scoped(ContentRepository::class);
        $this->app->scoped(OwnerSettings::class);

        // config/pricing.php with prices and plan wording published in the owner area.
        $this->app->scoped(
            PricingCatalog::class,
            fn ($app) => PricingCatalog::fromConfig(
                $app->make(PricingOverrides::class)->apply(config('pricing')),
                marketing: $app->make(ContentRepository::class)->planMarketing(),
            ),
        );

        // One set of storage connections per request or queue job.
        $this->app->scoped(StorageManager::class);

        $this->app->bind(StripeWebhookEndpointGateway::class, fn ($app, array $params) => new StripeApiWebhookEndpointGateway((string) ($params['secret'] ?? '')));
        $this->app->bind(SubscriptionManagementGateway::class, fn () => new StripeSubscriptionManagementGateway(
            config('services.stripe.secret'),
            (bool) config('services.stripe.allow_live_mode'),
        ));
        $this->app->bind(PaymentMethodPortalGateway::class, fn () => new StripePaymentMethodPortalGateway(
            config('services.stripe.secret'),
            config('services.stripe.payment_method_portal_configuration'),
            (bool) config('services.stripe.allow_live_mode'),
        ));
        $this->app->bind(InvoicePaymentReader::class, fn () => new StripeApiInvoicePaymentReader(
            config('services.stripe.secret'),
            (bool) config('services.stripe.allow_live_mode'),
        ));
        $this->app->bind(StripeSubscriptionReader::class, fn () => new StripeApiSubscriptionReader(
            config('services.stripe.secret'),
            (bool) config('services.stripe.allow_live_mode'),
        ));

        // The operator console reads findings only through this interface.
        $this->app->singleton(SecurityScanner::class, EngineScanner::class);

        // Vulnerability data only from a configured, trusted source (docs/SECURITY_ENGINE.md).
        $this->app->bind(VulnerabilitySource::class, fn () => match (config('security.vulnerabilities.source')) {
            'wordfence' => WordfenceFeed::fromConfig(),
            default => new NoVulnerabilitySource,
        });

        $this->app->bind(CheckoutGateway::class, fn () => new StripeCheckoutGateway(
            secret: config('services.stripe.secret'),
            allowLiveMode: config('services.stripe.allow_live_mode'),
        ));

        // Owner-managed coupons and recovery offer payments: same key rules as checkout.
        $this->app->bind(PromotionGateway::class, fn () => new StripePromotionGateway(
            secret: config('services.stripe.secret'),
            allowLiveMode: config('services.stripe.allow_live_mode'),
        ));
        $this->app->bind(OfferPaymentGateway::class, fn () => new StripeOfferPaymentGateway(
            secret: config('services.stripe.secret'),
            allowLiveMode: config('services.stripe.allow_live_mode'),
        ));
    }

    /**
     * Bootstrap any application services.
     */
    public function boot(): void
    {
        Blade::directive('displayDateTime', fn (string $expression) => "<?php echo e(app(\\App\\Support\\DisplayDateTime::class)->format({$expression})); ?>");

        URL::defaults(['locale' => config('localization.default', 'en')]);

        // staging-next never mails real customers (web process and queue workers alike).
        Event::listen(MessageSending::class, [StagingMailGuard::class, 'handle']);

        // Database-backed service credentials override their fixed config keys at runtime.
        // Never bake these values into bootstrap/cache/config.php.
        $arguments = $_SERVER['argv'] ?? [];
        $buildingConfigCache = $this->app->runningInConsole()
            && (in_array('config:cache', $arguments, true) || in_array('optimize', $arguments, true));
        if (! $buildingConfigCache) {
            $hasCredentialTable = false;
            try {
                $hasCredentialTable = Schema::hasTable('integration_credentials');
            } catch (\Throwable) {
                // Fresh installs and config-only commands can run before DB provisioning.
            }
            if ($hasCredentialTable) {
                $this->app->make(IntegrationCredentials::class)->apply();
            }
            $hasSettingsTable = false;
            try {
                $hasSettingsTable = Schema::hasTable('owner_settings');
            } catch (\Throwable) {
                // A fresh install can boot before migrations are provisioned.
            }
            if ($hasSettingsTable) {
                $this->app->make(OwnerSettings::class)->applyRuntimeConfiguration();
            }
        }

        // Behind a load balancer: trust its X-Forwarded-* headers only when configured (config/http.php).
        if (filled(config('http.trusted_proxies'))) {
            TrustProxies::at(config('http.trusted_proxies') === '*' ? '*' : array_map('trim', explode(',', (string) config('http.trusted_proxies'))));
        }

        // Generated links (emails, redirects, signed URLs) use https:// when the application runs on HTTPS.
        if (config('http.force_https')) {
            URL::forceScheme('https');
        }

        // Starting a checkout creates a Stripe session; keep it from being scripted.
        // Login and password forms: per email and per IP.
        RateLimiter::for('login', fn (Request $request) => [
            Limit::perMinute(5)->by(mb_strtolower((string) $request->input('email')).'|'.$request->ip()),
            Limit::perMinute(20)->by($request->ip()),
        ]);

        // Second sign-in step: keyed by the login waiting in this session, never by a posted field.
        RateLimiter::for('staff-mfa', fn (Request $request) => [
            Limit::perMinute(5)->by('mfa|'.(is_int($id = $request->session()->get('staff_mfa.pending.user_id')) ? $id : 'none').'|'.$request->ip()),
            Limit::perMinute(20)->by('mfa-ip|'.$request->ip()),
        ]);

        RateLimiter::for('password-email', fn (Request $request) => [
            Limit::perMinute(3)->by(mb_strtolower((string) $request->input('email'))),
            Limit::perMinute(10)->by($request->ip()),
        ]);

        // Connector pairing: per IP, since the caller has no identity yet.
        RateLimiter::for('connector-pair', fn (Request $request) => [
            Limit::perMinute(5)->by($request->ip()),
            Limit::perHour(20)->by($request->ip()),
        ]);

        RateLimiter::for('connector-release', fn (Request $request) => Limit::perMinute(6)->by($request->attributes->get('connector')?->uuid ?? $request->ip()));

        // Authenticated connector traffic: per connector (runs after connector.auth).
        RateLimiter::for('connector-api', fn (Request $request) => Limit::perMinute(30)->by(
            'connector:'.($request->attributes->get('connector')?->id ?? $request->ip()),
        ));

        // Backup chunks and restore downloads: many requests per backup, still per connector.
        RateLimiter::for('connector-transfer', fn (Request $request) => Limit::perMinute(600)->by(
            'connector-transfer:'.($request->attributes->get('connector')?->id ?? $request->ip()),
        ));

        // Admin access claims: a person clicking, so few; per connector.
        RateLimiter::for('connector-admin-access', fn (Request $request) => Limit::perMinute(20)->by(
            'connector-admin-access:'.($request->attributes->get('connector')?->id ?? $request->ip()),
        ));

        // Customers opening WordPress admin: per user and per website.
        RateLimiter::for('admin-access', fn (Request $request) => [
            Limit::perMinute(5)->by('admin-access:user:'.$request->user()?->id),
            // Throttling runs before route-model binding: the parameter may still be the UUID.
            Limit::perHour(20)->by('admin-access:website:'.(is_object($request->route('website')) ? $request->route('website')->uuid : (string) $request->route('website'))),
        ]);
        RateLimiter::for('admin-access-full', fn (Request $request) => Limit::perHour(5)->by('admin-access-full:user:'.$request->user()?->id));

        // Operator console: each operator is limited on its own; sensitive actions
        // also per website. The services keep their own limits on top.
        foreach (Permission::cases() as $permission) {
            Gate::define($permission->gate(), fn (User $user) => $user->hasOperatorPermission($permission));
        }

        // The internal backup download audits what its route gate turns away (the service never runs for those).
        Gate::after(function (?User $user, string $ability, ?bool $result): void {
            if ($user !== null && $result !== true && $ability === Permission::BackupsDownload->gate() && request()->routeIs('operator.websites.backups.download')) {
                try {
                    app(OperatorBackupDownloads::class)->auditGateRefusal($user);
                } catch (\Throwable) {
                    // The refusal itself stands whatever happens to its audit row.
                }
            }
        });

        // Owner area: every route names one of these; only owners pass.
        foreach (OwnerAbility::cases() as $ability) {
            Gate::define($ability->gate(), fn (User $user) => $ability->allows($user));
        }

        // Sensitive owner changes (prices, operators, customers, content): per owner.
        RateLimiter::for('owner-sensitive', fn (Request $request) => [
            Limit::perMinute(20)->by('owner-sensitive:'.$request->user()?->id),
            Limit::perHour(200)->by('owner-sensitive:'.$request->user()?->id),
        ]);
        RateLimiter::for('owner-ai-health', fn (Request $request) => [
            Limit::perMinute(2)->by('owner-ai-health:'.$request->user('owner')?->id),
            Limit::perHour(10)->by('owner-ai-health:'.$request->user('owner')?->id),
        ]);

        RateLimiter::for('owner-platform-backup', fn (Request $request) => Limit::perHour(2)->by('owner-platform-backup:'.$request->user('owner')?->id));
        RateLimiter::for('owner-platform-s3-probe', fn (Request $request) => Limit::perMinute(2)->by('owner-platform-s3-probe:'.$request->user('owner')?->id));
        // Calls that reach Stripe or a website: fewer.
        RateLimiter::for('owner-external', fn (Request $request) => Limit::perMinute(5)->by('owner-external:'.$request->user()?->id));
        RateLimiter::for('owner-settings-mail', fn (Request $request) => [
            Limit::perMinute(3)->by('owner-settings-mail:'.$request->user('owner')?->id),
            Limit::perHour(10)->by('owner-settings-mail:'.$request->user('owner')?->id),
        ]);
        // Coupons reach Stripe too, but a typo or two while typing a percentage must not lock the owner out.
        RateLimiter::for('owner-coupons', fn (Request $request) => [
            Limit::perMinute(10)->by('owner-coupons:'.$request->user()?->id),
            Limit::perHour(60)->by('owner-coupons:'.$request->user()?->id),
        ]);
        RateLimiter::for('staff-invitation', fn (Request $request) => [
            Limit::perMinute(5)->by('staff-invitation:'.$request->user()?->id),
            Limit::perHour(30)->by('staff-invitation:'.$request->user()?->id),
        ]);

        $operatorWebsite = fn (Request $request) => is_object($request->route('website')) ? $request->route('website')->uuid : (string) $request->route('website');
        RateLimiter::for('operator-action', fn (Request $request) => Limit::perMinute(30)->by('operator-action:'.$request->user()?->id));
        RateLimiter::for('operator-backup', fn (Request $request) => [
            Limit::perMinute(6)->by('operator-backup:'.$request->user()?->id),
            Limit::perHour(10)->by('operator-backup:website:'.$operatorWebsite($request)),
        ]);
        // Internal backup downloads move whole customer archives: few, per operator and per website.
        RateLimiter::for('operator-download', fn (Request $request) => [
            Limit::perMinute(2)->by('operator-download:'.$request->user()?->id),
            Limit::perHour(10)->by('operator-download:'.$request->user()?->id),
            Limit::perHour(20)->by('operator-download:website:'.$operatorWebsite($request)),
        ]);
        RateLimiter::for('operator-update', fn (Request $request) => [
            Limit::perMinute(10)->by('operator-update:'.$request->user()?->id),
            Limit::perHour(30)->by('operator-update:website:'.$operatorWebsite($request)),
        ]);
        RateLimiter::for('operator-restore', fn (Request $request) => [
            Limit::perMinute(3)->by('operator-restore:'.$request->user()?->id),
            Limit::perHour(5)->by('operator-restore:website:'.$operatorWebsite($request)),
        ]);
        RateLimiter::for('operator-security', fn (Request $request) => [
            Limit::perMinute(10)->by('operator-security:'.$request->user()?->id),
            Limit::perHour(30)->by('operator-security:website:'.$operatorWebsite($request)),
        ]);
        RateLimiter::for('operator-remediate', fn (Request $request) => [
            Limit::perMinute(3)->by('operator-remediate:'.$request->user()?->id),
            Limit::perHour(10)->by('operator-remediate:website:'.$operatorWebsite($request)),
        ]);
        RateLimiter::for('operator-connector', fn (Request $request) => [
            Limit::perMinute(5)->by('operator-connector:'.$request->user()?->id),
            Limit::perHour(10)->by('operator-connector:website:'.$operatorWebsite($request)),
        ]);

        // Customer account changes (profile, adding or disconnecting a website).
        RateLimiter::for('account', fn (Request $request) => [
            Limit::perMinute(20)->by('account:'.$request->user()?->id),
            Limit::perHour(200)->by('account:'.$request->user()?->id),
        ]);

        RateLimiter::for('vies-verification', fn (Request $request) => [
            Limit::perMinute(5)->by('vies-user:'.$request->user()?->id),
            Limit::perHour(15)->by('vies-ip:'.$request->ip()),
        ]);
        RateLimiter::for('owner-vies', fn (Request $request) => Limit::perMinute(5)->by('owner-vies:'.$request->user('owner')?->id));

        RateLimiter::for('checkout', fn (Request $request) => [
            Limit::perMinute(10)->by($request->ip()),
            Limit::perHour(30)->by($request->ip()),
        ]);

        // Per sender only: a statutory statement is always stored; App\Mail\WithdrawalMails limits the e-mails. One IPv6 customer
        // usually holds a whole /64, so that is the sender there.
        RateLimiter::for('withdrawal', function (Request $request): array {
            $address = @inet_pton((string) $request->ip());
            $sender = 'withdrawal:'.($address !== false && strlen($address) === 16 ? bin2hex(substr($address, 0, 8)) : $request->ip());

            return [Limit::perMinute(5)->by($sender), Limit::perHour(20)->by($sender)];
        });

        RateLimiter::for('checkout-preview', fn (Request $request) => [
            Limit::perMinute(30)->by($request->ip()),
            Limit::perHour(120)->by($request->ip()),
        ]);
    }
}
