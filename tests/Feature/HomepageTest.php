<?php

namespace Tests\Feature;

use App\Content\DemoDashboard;
use App\Models\User;
use App\Pricing\BillingInterval;
use App\Pricing\PricingCatalog;
use App\Pricing\ProductType;
use Illuminate\Support\Facades\Blade;
use Tests\TestCase;

class HomepageTest extends TestCase
{
    public function test_homepage_renders_with_seo_metadata(): void
    {
        $response = $this->get('/en/')
            ->assertOk()
            ->assertSee('<title>WordPress Operations and Maintenance | WP CareGrid</title>', false)
            ->assertSee('<meta name="description" content="Manage WordPress and WooCommerce updates, backups, security checks and site health from one operations platform.">', false)
            ->assertSee('WordPress maintained. Website working.');

        $this->assertSame(1, substr_count($response->getContent(), '<h1'));
    }

    public function test_homepage_design_is_scoped_to_the_homepage(): void
    {
        foreach (['/en/', '/hu/'] as $path) {
            $this->get($path)
                ->assertOk()
                ->assertSee('data-theme="day"', false)
                ->assertSee('marketing-home', false)
                ->assertSee('data-theme-toggle', false)
                ->assertSee('name="currency"', false)
                ->assertSee('NOIRLab/NSF/AURA/T. Slovinský')
                ->assertSee('https://creativecommons.org/licenses/by/4.0/', false);
        }

        foreach (['/en/pricing', '/hu/pricing', '/login'] as $path) {
            $this->get($path)
                ->assertOk()
                ->assertDontSee('data-theme="', false)
                ->assertDontSee('data-theme-toggle', false)
                ->assertDontSee('min-h-screen marketing-home', false)
                ->assertDontSee('NOIRLab');
        }
    }

    public function test_the_hero_title_may_break_after_a_hyphen_and_keeps_every_letter(): void
    {
        foreach ([
            'WordPress-karbantartás vállalkozásoknak' => ['WordPress-', 'karbantartás', 'vállalkozásoknak'],
            'Mentés – frissítés 24-7 -x' => ['Mentés', '–', 'frissítés', '24-7', '-x'],
        ] as $title => $parts) {
            $xpath = $this->xpath('<h1>'.Blade::render('<x-sections.letters :text="$title" />', ['title' => $title]).'</h1>');
            $words = array_map(fn ($node) => $node->textContent, iterator_to_array($xpath->query('//span[@class="hp-word"]')));

            $this->assertSame($parts, $words);
            $this->assertSame($title, trim($xpath->query('//h1')->item(0)->textContent));
        }
    }

    public function test_without_javascript_hidden_texts_open_and_dead_controls_disappear(): void
    {
        $html = $this->get('/hu/')->assertOk()->getContent();
        $this->assertSame(1, preg_match('#<noscript><style>(.*?)</style></noscript>#s', $html, $match));
        $this->assertStringContainsString('main [x-cloak] { display: block !important; }', $match[1]);
        $this->assertSame(4, substr_count($html, 'data-needs-js') - substr_count($match[1], 'data-needs-js'));
        $this->get('/hu/pricing')->assertDontSee('<noscript><style>', false);
    }

    public function test_every_plan_button_leads_to_the_contact_section_whatever_the_release_profile(): void
    {
        foreach (['marketing_only', 'invitation_beta'] as $profile) {
            config(['marketing_release.profile' => $profile]);

            foreach (['/en/', '/hu/'] as $path) {
                $xpath = $this->xpath($this->get($path)->assertOk()->getContent());
                $links = $xpath->query('//section[@id="pricing"]//article//a');

                $this->assertSame(6, $links->length);
                foreach ($links as $link) {
                    $this->assertSame('#contact', $link->getAttribute('href'));
                    $this->assertStringStartsWith(__('pricing.contact_for_plan', [], trim($path, '/')), trim($link->textContent));
                }
                $this->assertSame(1, $xpath->query('//section[@id="contact"]//a[starts-with(@href, "mailto:")]')->length);
                $this->assertSame(0, $xpath->query('//section[@id="pricing"]//*[contains(@href, "/checkout")]')->length);
            }
        }
    }

    public function test_both_product_lines_and_billing_periods_show_the_catalogue_prices(): void
    {
        $xpath = $this->xpath($this->get('/hu/')->getContent());
        $this->assertSame(0, $xpath->query('//section[@id="pricing"]//*[@role="tablist"]')->length);

        app()->setLocale('hu');
        foreach (ProductType::cases() as $type) {
            foreach (app(PricingCatalog::class)->offers($type) as $offer) {
                $card = $xpath->query('//div[@id="pricing-'.$type->value.'"]//article[@aria-labelledby="plan-'.$offer->plan->id().'"]')->item(0);
                $this->assertNotNull($card);

                foreach (BillingInterval::cases() as $interval) {
                    $price = $xpath->query('.//*[@data-price="'.$interval->value.'"]//span', $card)->item(0);
                    $this->assertSame($offer->price($interval)->money->format(), trim($price->textContent));
                }
                // "Ten monthly fees" is a statement about the catalogue, so it is checked against it.
                $this->assertSame(10 * $offer->price(BillingInterval::Monthly)->money->amount, $offer->price(BillingInterval::Annual)->money->amount);
                $this->assertStringContainsString('Éves fizetés: tíz havi díj, két hónap ingyen', $card->textContent);
            }
        }
    }

    public function test_checks_that_do_not_run_yet_are_marked_as_planned(): void
    {
        foreach (['en' => 'Planned', 'hu' => 'Tervezett'] as $locale => $planned) {
            $rows = $this->xpath($this->get("/$locale/")->getContent())->query('//section[@aria-labelledby="woocommerce-title"]//dl/div');
            $this->assertSame(6, $rows->length);
            foreach (['product', 'cart', 'checkout', 'payment', 'order', 'email'] as $index => $step) {
                $this->assertStringContainsString(__("home.woocommerce.flow.$step", [], $locale), $rows->item($index)->textContent);
                $this->assertSame($index >= 2, str_contains($rows->item($index)->textContent, $planned), "$locale $step");
            }
        }
    }

    public function test_homepage_never_claims_total_security_or_uses_ai_wording(): void
    {
        foreach (['en', 'hu'] as $locale) {
            $text = mb_strtolower(strip_tags(preg_replace('#<(style|script)\b.*?</\1>#s', '', $this->get("/$locale/")->getContent())));
            foreach (['100%', 'ai-powered', 'next-generation', 'revolutionary', 'malware-free', 'garantált védelem', 'guaranteed protection', 'forradalmi'] as $claim) {
                $this->assertStringNotContainsString($claim, $text, $locale);
            }
        }
    }

    public function test_photos_are_responsive_sized_and_described_and_only_the_hero_photo_loads_eagerly(): void
    {
        foreach (['/en/', '/hu/'] as $path) {
            $xpath = $this->xpath($this->get($path)->getContent());
            // Older libxml2 does not know <source> as a void element and nests the <img> inside it: accept both trees.
            $images = $xpath->query('//main//picture//img');
            $this->assertSame(3, $images->length);
            foreach ($images as $index => $image) {
                foreach (['width', 'height', 'alt'] as $attribute) {
                    $this->assertNotSame('', $image->getAttribute($attribute), "$path $attribute");
                }
                $this->assertSame($index === 0 ? '' : 'lazy', $image->getAttribute('loading'));
                $this->assertStringContainsString('480w', $xpath->query('ancestor::picture//source[@type="image/webp"]', $image)->item(0)->getAttribute('srcset'));
            }
        }
    }

    public function test_homepage_components_take_colours_from_tokens(): void
    {
        $files = [
            resource_path('views/pages/home.blade.php'),
            ...glob(resource_path('views/components/sections/*.blade.php')),
            ...glob(resource_path('views/components/{pricing,faq,dashboard,activity}/*.blade.php'), GLOB_BRACE),
        ];
        $this->assertNotEmpty($files);
        foreach ($files as $file) {
            $this->assertDoesNotMatchRegularExpression('/(?<!&)#[0-9a-f]{6}\b|rgb\(/i', file_get_contents($file), $file);
        }
    }

    private function xpath(string $html): \DOMXPath
    {
        $document = new \DOMDocument;
        $previousErrorMode = libxml_use_internal_errors(true);
        $document->loadHTML('<?xml encoding="UTF-8">'.$html);
        libxml_clear_errors();
        libxml_use_internal_errors($previousErrorMode);

        return new \DOMXPath($document);
    }

    /** config/marketing.php as it is loaded with this environment value. */
    private function marketingConfigWith(string $name, string $value): array
    {
        [$_ENV[$name], $_SERVER[$name]] = [$value, $value];
        putenv("{$name}={$value}");

        try {
            return require config_path('marketing.php');
        } finally {
            unset($_ENV[$name], $_SERVER[$name]);
            putenv($name);
        }
    }

    public function test_login_links_to_the_customer_login_even_when_the_setting_is_empty(): void
    {
        config(['marketing_release.profile' => 'invitation_beta']);
        // .env.example ships "MARKETING_LOGIN_URL=" with no value; it used to
        // leave the header Login as a button that went nowhere.
        config(['marketing' => $this->marketingConfigWith('MARKETING_LOGIN_URL', '')]);
        $html = $this->get('/en/')->assertOk()->getContent();

        $this->assertSame('/login', config('marketing.links.login'));
        $this->assertSame(3, substr_count($html, 'href="/login"'), 'Header, mobile menu and footer.');
        $this->assertDoesNotMatchRegularExpression('#<button[^>]*>\s*Login\s*</button>#', $html);
        $this->get('/login')->assertOk();

        config(['marketing' => $this->marketingConfigWith('MARKETING_LOGIN_URL', 'https://app.example.com/login')]);
        $this->assertSame(3, substr_count($this->get('/en/')->getContent(), 'href="https://app.example.com/login"'));
    }

    public function test_marketing_only_hides_guest_and_authenticated_header_navigation_but_keeps_marketing_content(): void
    {
        config([
            'marketing_release.profile' => 'marketing_only',
        ]);

        $guestHtml = $this->get('/en/')->assertOk()->getContent();
        $this->assertSame(0, substr_count($guestHtml, 'href="'.config('marketing.links.login').'"'), 'Guest desktop, mobile and footer Login links must be hidden.');
        $this->assertStringNotContainsString('href="'.route('account.dashboard').'"', $guestHtml);
        $this->assertStringContainsString(config('marketing.links.contact'), $guestHtml, 'The footer contact link remains available.');
        $this->assertStringContainsString('id="pricing"', $guestHtml);

        $authenticatedHtml = $this->actingAs(User::factory()->make())
            ->get('/en/')
            ->assertOk()
            ->getContent();

        $this->assertStringNotContainsString('href="'.route('account.dashboard').'"', $authenticatedHtml, 'Authenticated desktop and mobile Account links must be hidden.');
        $this->assertStringNotContainsString('href="'.config('marketing.links.login').'"', $authenticatedHtml);
        $this->assertStringContainsString(config('marketing.links.contact'), $authenticatedHtml);
        $this->assertStringContainsString('id="pricing"', $authenticatedHtml);
    }

    public function test_non_marketing_only_profile_keeps_authenticated_account_navigation(): void
    {
        config(['marketing_release.profile' => 'invitation_beta']);

        $html = $this->actingAs(User::factory()->make())
            ->get('/en/')
            ->assertOk()
            ->getContent();

        $this->assertSame(2, substr_count($html, 'href="'.route('account.dashboard').'"'), 'Desktop and mobile Account links remain outside marketing_only.');
    }

    public function test_no_translation_keys_leak_into_the_page(): void
    {
        $html = $this->get('/en/')->getContent();

        $this->assertDoesNotMatchRegularExpression('/>\s*(home|pricing|dashboard|status)\.[a-z_]+(\.[a-z_]+)*\s*</', $html);
        $this->assertDoesNotMatchRegularExpression('/"(home|pricing|dashboard|status)\.[a-z_]+\.[a-z_.]+"/', $html);
    }

    public function test_sections_appear_in_the_agreed_order(): void
    {
        $this->get('/en/')->assertSeeInOrder([
            'We work in the background. You see it all clearly.',
            'Checks after updates',
            'Up and running in three steps.',
            'WordPress doesn&#039;t maintain itself.',
            'We don&#039;t just update. We check.',
            'Plans and pricing',
            'All your websites in one place.',
            'Expired licenses don&#039;t go unnoticed.',
            'For stores, we check more.',
            'Need more than maintenance?',
            'See recorded site activity.',
            'Frequently asked questions',
            'Keep your WordPress maintained.',
            '&copy; '.now()->year.' WP CareGrid',
        ], false);
    }

    public function test_all_agreed_prices_are_rendered(): void
    {
        $this->post(route('currency.update'), ['currency' => 'HUF']);
        $response = $this->get('/en/');

        foreach (['8,990', '89,900', '18,990', '189,900', '28,990', '289,900', '14,900', '149,000', '24,900', '249,000', '39,900', '399,000'] as $amount) {
            $response->assertSee('>'.$amount."\u{00A0}Ft<", false);
        }

        $response
            ->assertSee('Ft')
            ->assertSee('/ month')
            ->assertSee('/ year')
            ->assertSee('2 months free')
            ->assertSee('Most popular')
            ->assertSee('These are final prices; no VAT is added.');
    }

    public function test_approved_brand_assets_are_used(): void
    {
        $this->get('/en/')
            ->assertOk()
            // Grid mark from design/brand/logo, with its single accent square.
            ->assertSee('fill="#5B8C72"', false)
            // Descriptor only on the large footer logo, not in the header.
            ->assertSee('WORDPRESS MAINTENANCE')
            ->assertSee('favicon.svg')
            ->assertSee('apple-touch-icon.png');
    }

    public function test_key_service_messages_are_present(): void
    {
        $this->get('/en/')
            ->assertSee('Where supported by the plan and site setup, maintenance includes a backup, updates and technical checks. Business and Secure plans add a manual check of key pages.')
            ->assertSeeInOrder(['Step 01', 'Backup', 'Step 02', 'Update', 'Step 03', 'Check', 'Step 04', 'Manual check', 'Step 05', 'Done'])
            ->assertSee('WP CareGrid records it and shows it in your dashboard')
            ->assertSee('Not every plugin license can be checked automatically')
            ->assertSee('Custom development is a separate service')
            ->assertSeeInOrder(['Product', 'Cart', 'Checkout', 'Payment', 'Order', 'Email']);
    }

    public function test_dashboard_previews_are_labelled_as_demo_data(): void
    {
        $html = $this->get('/en/')
            ->assertSee('Demo data')
            ->assertSee('Illustrative figures, not real customer data.')
            ->assertSeeInOrder(['Last backup', 'Updates', 'Security', 'License', 'Status'])
            ->assertSee('Issue found')
            ->assertSee('3 pending')
            ->assertSee("Third-party plugin and theme licenses remain the customer's responsibility.")
            ->getContent();

        $document = new \DOMDocument;
        $previousErrorMode = libxml_use_internal_errors(true);
        $document->loadHTML($html);
        libxml_clear_errors();
        libxml_use_internal_errors($previousErrorMode);
        $xpath = new \DOMXPath($document);

        $this->assertSame(0, $xpath->query('//section[@aria-labelledby="hero-title"]//figure')->length, 'The hero should not contain a dashboard preview.');
        $this->assertSame(1, $xpath->query('//section[@aria-labelledby="dashboard-title"]//figure')->length, 'The complete dashboard section should retain one demonstration.');
    }

    public function test_localized_homepages_preserve_hero_calls_to_action_and_how_anchor(): void
    {
        foreach ([
            '/en/' => ['We work in the background. You see it all clearly.', 'View plans', 'How it works'],
            '/hu/' => ['A háttérben dolgozunk. Ön tisztán lát.', 'Csomagok megtekintése', 'Hogyan működik'],
        ] as $path => [$heading, $primary, $secondary]) {
            $html = $this->get($path)->assertOk()->assertSee($heading)->getContent();
            preg_match('#<section aria-labelledby="hero-title".*?</section>#s', $html, $hero);
            $this->assertNotEmpty($hero, "The localized hero is missing on {$path}.");
            preg_match_all('#<a\\b[^>]*href="([^"]*)"[^>]*>(.*?)</a>#s', $hero[0], $links);

            $this->assertCount(2, $links[0], "Both existing hero CTAs must remain on {$path}.");
            $this->assertStringContainsString('#pricing', $links[1][0]);
            $this->assertStringContainsString('#how-it-works', $links[1][1]);
            $this->assertStringContainsString($primary, html_entity_decode(strip_tags($links[2][0])));
            $this->assertStringContainsString($secondary, html_entity_decode(strip_tags($links[2][1])));
            $this->assertStringNotContainsString('<figure', $hero[0]);
        }
    }

    public function test_interactive_controls_expose_their_state(): void
    {
        $this->get('/en/')
            ->assertSee('aria-controls="mobile-menu"', false)
            ->assertSee('aria-controls="faq-1-panel"', false)
            ->assertSee('aria-pressed="true"', false);
    }

    public function test_public_demo_ui_uses_only_reserved_example_domains(): void
    {
        $html = $this->get('/en/')->getContent();

        foreach (['fndeco.com', 'petplaza.hu', 'A WordPress doesn'] as $forbidden) {
            $this->assertStringNotContainsString($forbidden, $html);
        }

        // Every domain-looking value in the demo data is an RFC 2606/6761 example name.
        $demo = json_encode([
            DemoDashboard::sites(),
            DemoDashboard::latestUpdateRun(),
            DemoDashboard::pendingUpdates(),
            DemoDashboard::licenses(),
            DemoDashboard::licenseStates(),
            DemoDashboard::activity(),
        ]);
        preg_match_all('/"(?:domain|site)":"([^"]+)"/', $demo, $matches);

        $this->assertNotEmpty($matches[1]);
        foreach (array_unique($matches[1]) as $domain) {
            $this->assertMatchesRegularExpression('/(^|\.)example(\.(com|org|net))?$/', $domain, "{$domain} is not a reserved example domain.");
        }
    }

    public function test_full_dashboard_count_matches_the_sites_shown(): void
    {
        $sites = DemoDashboard::sites();

        $this->get('/en/')->assertSee(count($sites).' sites');
        $this->assertCount(6, $sites);
        $this->assertSame(7, array_sum(array_column($sites, 'updates')));
        $this->assertSame(4, count(array_filter($sites, fn ($site) => $site['updates'] > 0)));
        $this->assertSame(1, count(array_filter($sites, fn ($site) => $site['security'] === 'issue')));
        $this->assertSame(2, count(array_filter($sites, fn ($site) => $site['license'] === 'expired')));
    }

    public function test_pricing_cards_render_exactly_the_catalogue_features(): void
    {
        $catalog = app(PricingCatalog::class);
        $html = $this->get('/en/')->getContent();

        foreach (ProductType::cases() as $type) {
            foreach ($catalog->offers($type) as $offer) {
                // Isolate this plan's card.
                $this->assertSame(1, preg_match('#<article\s+aria-labelledby="plan-'.$offer->plan->id().'".*?</article>#s', $html, $card));
                preg_match_all('#<li class="flex gap-3">.*?<span>(.*?)</span>#s', $card[0], $items);
                $rendered = array_map(fn ($item) => html_entity_decode(trim($item)), $items[1]);

                $expected = $offer->highlightedFeatures();
                if ($offer->previousPlan) {
                    array_unshift($expected, "Everything in {$offer->previousPlan->name}");
                }

                $this->assertSame($expected, $rendered, "Card for {$offer->plan->id()} differs from the pricing data.");

                // Every listed feature (apart from the summary line) is in the plan's full list.
                foreach ($offer->highlightedFeatures() as $feature) {
                    $this->assertContains($feature, $offer->plan->featureLabels());
                }
                $backupFeature = collect($offer->plan->features)->first(fn ($feature) => $feature->key === 'remote_backups');
                $this->assertNotNull($backupFeature, "Plan {$offer->plan->id()} must retain its backup feature.");
                $this->assertStringContainsString($backupFeature->label, $card[0]);
            }
        }
    }

    public function test_public_text_promises_no_functional_check_or_notification_that_does_not_run(): void
    {
        // D6 (docs/REMOTE_UPDATES_PLAN.md): until the checks exist, the public copy says what actually runs.
        foreach (['en', 'hu'] as $locale) {
            $html = mb_strtolower(strip_tags($this->get("/$locale/")->assertOk()->getContent()));
            $this->assertStringNotContainsString($locale === 'en' ? 'functional test' : 'funkcionális teszt', $html);
            $this->assertStringNotContainsString($locale === 'en' ? 'functional checks' : 'funkcionális ellenőrzés', $html);
            $this->assertStringNotContainsString($locale === 'en' ? 'notifies the website owner' : 'értesíti a weboldal tulajdonosát', $html);
        }
        foreach (['en', 'hu'] as $locale) {
            foreach (['checkout_flow_check', 'payment_email_checks'] as $key) {
                $this->assertMatchesRegularExpression('/\((planned|tervezett)\)$/u', __("pricing.features.$key", [], $locale));
            }
            $this->assertStringContainsString($locale === 'en' ? 'Manual' : 'kézi', __('pricing.features.functional_checks', [], $locale));
            // The WooCommerce FAQ may name the checkout and payment e-mail checks only as planned.
            $faq = __('home.faq.items.woocommerce.answer', [], $locale);
            $this->assertStringContainsString($locale === 'en' ? 'are planned and not yet part of the service' : 'tervezett, de még nem része a szolgáltatásnak', $faq);
            $this->assertStringNotContainsString($locale === 'en' ? 'also check the checkout flow' : 'e-maileket is ellenőrzi', $faq);
        }
    }
}
