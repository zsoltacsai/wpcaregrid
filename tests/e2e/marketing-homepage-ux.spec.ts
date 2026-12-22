import { readFile } from 'node:fs/promises';
import path from 'node:path';
import { expect, test, type Locator } from '@playwright/test';

const baseUrl = process.env.E2E_BASE_URL;
const localBaseUrl = baseUrl ? new URL(baseUrl) : null;

test.skip(
    !localBaseUrl || localBaseUrl.protocol !== 'http:' || !['127.0.0.1', 'localhost'].includes(localBaseUrl.hostname),
    'Set E2E_BASE_URL to a running synthetic application on localhost or 127.0.0.1.',
);

/** WCAG contrast of an element's text on its own background, read back as painted pixels so any colour syntax works. */
const contrast = (element: Locator) => element.evaluate((node) => {
    const style = getComputedStyle(node);
    const paint = document.createElement('canvas').getContext('2d', { willReadFrequently: true })!;
    const luminance = (color: string) => {
        paint.clearRect(0, 0, 1, 1);
        paint.fillStyle = color;
        paint.fillRect(0, 0, 1, 1);
        const [r, g, b] = [...paint.getImageData(0, 0, 1, 1).data].slice(0, 3).map((value) => {
            const c = value / 255;

            return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
        });

        return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    const [dark, light] = [luminance(style.color), luminance(style.backgroundColor)].sort((a, b) => a - b);

    return (light + 0.05) / (dark + 0.05);
});

for (const locale of ['en', 'hu'] as const) {
    for (const viewport of [
        { name: 'mobile-320', width: 320, height: 780 },
        { name: 'mobile-375', width: 375, height: 812 },
        { name: 'mobile-390', width: 390, height: 844 },
        { name: 'tablet-768', width: 768, height: 1024 },
        { name: 'desktop-1440', width: 1440, height: 900 },
    ]) {
        test(`${locale} homepage ${viewport.width}px (${viewport.name}): layout, CTA and anchor regressions`, async ({ page }, testInfo) => {
            const pageErrors: string[] = [];
            const consoleErrors: string[] = [];
            const externalRequests: string[] = [];
            page.on('pageerror', (error) => pageErrors.push(error.message));
            page.on('console', (message) => {
                if (message.type() === 'error') consoleErrors.push(message.text());
            });

            // The isolated Windows QA worktree may expose public/build through a junction.
            // Serve only Vite build assets from that local directory; Laravel pages still
            // come from the running local app, and no external request is substituted.
            await page.route('**/build/assets/**', async (route) => {
                const assetName = path.basename(new URL(route.request().url()).pathname);
                if (!/^[A-Za-z0-9._-]+$/.test(assetName)) {
                    await route.abort();
                    return;
                }

                const assetRoot = path.resolve(process.cwd(), 'public/build/assets');
                const assetPath = path.resolve(assetRoot, assetName);
                if (!assetPath.startsWith(`${assetRoot}${path.sep}`)) {
                    await route.abort();
                    return;
                }

                const contentTypes: Record<string, string> = {
                    '.css': 'text/css',
                    '.js': 'application/javascript',
                    '.woff': 'font/woff',
                    '.woff2': 'font/woff2',
                    '.webp': 'image/webp',
                    '.jpg': 'image/jpeg',
                };
                const contentType = contentTypes[path.extname(assetPath).toLowerCase()];
                if (!contentType) {
                    await route.abort();
                    return;
                }

                await route.fulfill({ body: await readFile(assetPath), contentType });
            });
            await page.route('**/*', async (route) => {
                const requestUrl = new URL(route.request().url());
                if (!localBaseUrl || requestUrl.origin !== localBaseUrl.origin) {
                    externalRequests.push(requestUrl.origin);
                    await route.abort();
                    return;
                }

                // Give the local build-asset shim above first chance to serve the asset.
                await route.fallback();
            });

            await page.setViewportSize({ width: viewport.width, height: viewport.height });
            await page.goto(`/${locale}/`);

            await expect(page.locator('html')).toHaveAttribute('lang', locale);
            // The letters are split for the animation; the full sentence is the accessible name.
            await expect(page.getByRole('heading', { level: 1, name: locale === 'en' ? 'We work in the background. You see it all clearly.' : 'A háttérben dolgozunk. Ön tisztán lát.' })).toBeVisible();

            const hero = page.locator('section[aria-labelledby="hero-title"]');
            const heroLinks = hero.getByRole('link');
            await expect(heroLinks).toHaveCount(2);
            await expect(heroLinks.nth(0)).toContainText(locale === 'en' ? 'View plans' : 'Csomagok megtekintése');
            await expect(heroLinks.nth(0)).toHaveAttribute('href', /#pricing$/);
            await expect(heroLinks.nth(1)).toContainText(locale === 'en' ? 'How it works' : 'Hogyan működik');
            await expect(heroLinks.nth(1)).toHaveAttribute('href', /#how-it-works$/);
            await expect(hero.locator('figure')).toHaveCount(0);
            await expect(page.locator('body')).toHaveClass(/marketing-home/);
            await expect(page.locator('header a[aria-label]').first().locator('svg').first()).toBeVisible();
            await expect(page.locator('body')).toHaveCSS('font-family', /Inter/);

            const dashboard = page.locator('section[aria-labelledby="dashboard-title"]');
            await expect(dashboard.locator('figure')).toHaveCount(1);
            await expect(dashboard).toContainText(
                locale === 'en' ? 'Illustrative figures, not real customer data.' : 'Szemléltető adatok, nem valódi ügyféladatok.',
            );
            const sectionOrder = await page.locator('main > section').evaluateAll((sections) =>
                sections.map((section) => section.id),
            );
            const servicesIndex = sectionOrder.indexOf('services');
            expect(servicesIndex).toBeGreaterThanOrEqual(0);
            expect(sectionOrder[servicesIndex + 1]).toBe('how-it-works');

            const dimensions = await page.evaluate(() => ({
                viewport: document.documentElement.clientWidth,
                document: document.documentElement.scrollWidth,
                body: document.body.scrollWidth,
                hero: (() => {
                    const rect = document.querySelector('#hero-title').getBoundingClientRect();
                    return { left: rect.left, right: rect.right, width: rect.width };
                })(),
                cards: [...document.querySelectorAll('#pricing li > article')].map((element) => {
                    const rect = element.getBoundingClientRect();
                    return { left: rect.left, right: rect.right };
                }),
            }));
            expect(dimensions.document).toBeLessThanOrEqual(dimensions.viewport);
            expect(dimensions.body).toBeLessThanOrEqual(dimensions.viewport);
            expect(dimensions.hero.left).toBeGreaterThanOrEqual(0);
            expect(dimensions.hero.right).toBeLessThanOrEqual(dimensions.viewport);
            expect(dimensions.cards.every((card) => card.left >= 0 && card.right <= dimensions.viewport)).toBe(true);

            await page.screenshot({ path: testInfo.outputPath(`${locale}-${viewport.name}-after.png`), fullPage: true });
            await hero.screenshot({ path: testInfo.outputPath(`${locale}-${viewport.name}-hero.png`) });

            await page.keyboard.press('Tab');
            const activeElement = page.locator(':focus');
            await expect(activeElement).toBeVisible();
            const focusState = await activeElement.evaluate((element) => ({
                name: element.textContent?.trim(),
                visible: element.matches(':focus-visible'),
                outlineStyle: getComputedStyle(element).outlineStyle,
                outlineWidth: getComputedStyle(element).outlineWidth,
            }));
            expect(focusState.visible).toBe(true);
            expect(focusState.outlineStyle).not.toBe('none');
            expect(focusState.outlineWidth).not.toBe('0px');
            await page.screenshot({ path: testInfo.outputPath(`${locale}-${viewport.name}-keyboard.png`) });

            await page.reload();
            for (let tabPress = 0; tabPress < 20; tabPress += 1) {
                await page.keyboard.press('Tab');
                if (await heroLinks.nth(1).evaluate((element) => element === document.activeElement)) break;
            }
            await expect(heroLinks.nth(1)).toBeFocused();
            expect(await heroLinks.nth(1).evaluate((element) => element.matches(':focus-visible'))).toBe(true);
            await page.keyboard.press('Enter');
            await expect(page).toHaveURL(new RegExp(`/${locale}/#how-it-works$`));
            await expect(page.locator('#how-it-works')).toBeVisible();

            if (viewport.width === 1440) {
                const pricing = page.locator('#pricing');
                await expect(pricing.locator('[role="tablist"]')).toHaveCount(0);
                await expect(pricing.locator('article:visible')).toHaveCount(6);
                for (const link of await pricing.locator('a[data-marketing-plan]').all()) await expect(link).toHaveAttribute('href', '#contact');

                const billingOptions = pricing.locator('[role="group"] button[aria-pressed]');
                await expect(billingOptions).toHaveCount(2);
                await billingOptions.nth(1).click();
                await expect(billingOptions.nth(1)).toHaveAttribute('aria-pressed', 'true');
                await expect(pricing).toContainText(locale === 'en' ? '2 months free' : '2 hónap ingyenes');
                await expect(pricing.locator('[data-price="annual"]:visible')).toHaveCount(6);
                await expect(pricing.locator('[data-price="monthly"]:visible')).toHaveCount(0);

                const currencySelect = pricing.locator('#display-currency');
                await expect(currencySelect).toBeVisible();
                const currencyOptions = await currencySelect.locator('option').evaluateAll((options) =>
                    options.map((option) => (option as HTMLOptionElement).value),
                );
                expect(currencyOptions.length).toBeGreaterThan(1);
                const selectedCurrency = await currencySelect.inputValue();
                const alternateCurrency = currencyOptions.find((currency) => currency !== selectedCurrency);
                expect(alternateCurrency).toBeDefined();
                const firstAnnualPrice = pricing.locator('[data-price="annual"]:visible').first()
                    .locator('p.flex > span').first();
                const priceBeforeCurrencyChange = (await firstAnnualPrice.textContent())?.trim();
                await currencySelect.selectOption(alternateCurrency as string);
                await expect(currencySelect).toHaveValue(alternateCurrency as string);
                await expect(pricing).toContainText(alternateCurrency as string);
                // Currency selection is a server-backed display preference and
                // reloads the page, so the pricing component returns to its
                // default monthly interval. Re-select annual before comparing
                // the rendered market price.
                await billingOptions.nth(1).click();
                await expect(billingOptions.nth(1)).toHaveAttribute('aria-pressed', 'true');
                await expect(firstAnnualPrice).not.toHaveText(priceBeforeCurrencyChange ?? '');
                await expect(page).not.toHaveURL(/checkout|register/);
            }

            expect(pageErrors).toEqual([]);
            expect(consoleErrors).toEqual([]);
            expect(externalRequests).toEqual([]);

            if (viewport.width < 1024) {
                const menuButton = page.locator('header button[x-ref="menuButton"]');
                await menuButton.focus();
                await page.keyboard.press('Enter');
                await expect(page.locator('#mobile-menu')).toBeVisible();
                await page.keyboard.press('Escape');
                await expect(page.locator('#mobile-menu')).toBeHidden();
                await expect(menuButton).toBeFocused();
                expect(await menuButton.evaluate((element) => element.matches(':focus-visible'))).toBe(true);
            }
        });
    }
}

// Motion preference, day/night switch and layout stability. The layout-shift value is a synthetic,
// single-run headless measurement on the local test application; it is not a field Core Web Vitals result.
for (const locale of ['en', 'hu'] as const) {
    test(`${locale} motion: none with reduced motion, and every heading ends up visible otherwise`, async ({ browser }) => {
        const reduced = await browser.newContext({ reducedMotion: 'reduce', viewport: { width: 1440, height: 900 }, baseURL: localBaseUrl?.origin });
        const reducedPage = await reduced.newPage();
        await reducedPage.goto(`/${locale}/`);
        expect(await reducedPage.evaluate(() => document.getAnimations().length)).toBe(0);
        const hidden = () => [...document.querySelectorAll('main h1 *, main h2, main h2 *, main h3, main h3 *, main [data-reveal]')]
            .filter((element) => Number(getComputedStyle(element).opacity) < 1).length;
        expect(await reducedPage.evaluate(hidden)).toBe(0);
        await reduced.close();

        const motion = await browser.newContext({ reducedMotion: 'no-preference', viewport: { width: 1440, height: 900 }, baseURL: localBaseUrl?.origin });
        const motionPage = await motion.newPage();
        await motionPage.goto(`/${locale}/`);
        expect(await motionPage.evaluate(() => document.getAnimations().length)).toBeGreaterThan(0);
        const height = await motionPage.evaluate(() => document.documentElement.scrollHeight);
        for (let y = 0; y < height; y += 600) {
            await motionPage.mouse.wheel(0, 600);
            await motionPage.waitForTimeout(60);
        }
        await expect.poll(() => motionPage.evaluate(hidden)).toBe(0);
        await motion.close();
    });

    test(`${locale} day/night switch follows the system, remembers the choice and is keyboard operable`, async ({ browser }) => {
        const context = await browser.newContext({ colorScheme: 'dark', viewport: { width: 1440, height: 900 }, baseURL: localBaseUrl?.origin });
        const page = await context.newPage();
        await page.goto(`/${locale}/`);
        const root = page.locator('html');
        const button = page.locator('[data-theme-toggle]:visible');
        await expect(root).toHaveAttribute('data-theme', 'night');
        await expect(button).toHaveAccessibleName(locale === 'en' ? 'Night mode' : 'Éjszakai mód');
        await expect(button).toHaveAttribute('aria-pressed', 'true');
        await button.focus();
        await page.keyboard.press('Enter');
        await expect(root).toHaveAttribute('data-theme', 'day');
        await expect(button).toHaveAttribute('aria-pressed', 'false');
        await page.reload();
        await expect(root).toHaveAttribute('data-theme', 'day');
        await page.goto(`/${locale}/pricing`);
        await expect(root).not.toHaveAttribute('data-theme');
        await context.close();
    });

    test(`${locale} links inside the page land on their section although later sections are laid out lazily`, async ({ page }) => {
        await page.setViewportSize({ width: 390, height: 844 });
        for (const id of ['contact', 'faq']) {
            // Once from a click on a page that has just loaded, once from the address.
            for (const direct of [false, true]) {
                await page.goto('about:blank');
                await page.goto(`/${locale}/${direct ? `#${id}` : ''}`);
                if (!direct) {
                    await page.evaluate((hash) => {
                        const link = document.querySelector<HTMLAnchorElement>('header a')!;
                        link.href = `#${hash}`;
                        link.click();
                    }, id);
                }
                await expect.poll(() => page.evaluate((target) => {
                    const top = document.getElementById(target)!.getBoundingClientRect().top;
                    return top > 0 && top < 130;
                }, id), { message: `${id} direct=${direct}`, timeout: 15_000 }).toBe(true);
            }
        }
    });

    test(`${locale} price switch and FAQ answer the first click even before they are near the screen`, async ({ page }) => {
        await page.setViewportSize({ width: 1440, height: 700 });
        await page.goto(`/${locale}/`);
        // The header has started; dispatched clicks do not scroll, so the widgets below have not.
        const started = (selector: string) => page.locator(selector).first()
            .evaluate((element) => '_x_dataStack' in element);
        await expect.poll(() => started('header[x-data]')).toBe(true);
        expect(await started('#faq [x-data]')).toBe(false);

        const annual = page.locator('#pricing button[aria-pressed]').nth(1);
        await annual.dispatchEvent('click');
        await expect(annual).toHaveAttribute('aria-pressed', 'true');

        const question = page.locator('#faq button[aria-expanded]').first();
        await question.dispatchEvent('click');
        await expect(question).toHaveAttribute('aria-expanded', 'true');
    });

    test(`${locale} skip link and selected annual badge are readable by day and night`, async ({ browser }) => {
        for (const colorScheme of ['light', 'dark'] as const) {
            const context = await browser.newContext({ colorScheme, reducedMotion: 'reduce', viewport: { width: 1440, height: 900 }, baseURL: localBaseUrl?.origin });
            const page = await context.newPage();
            await page.goto(`/${locale}/`);
            await page.keyboard.press('Tab');
            const skip = page.locator('a[href="#main"]');
            await expect(skip).toBeFocused();
            expect.soft(await contrast(skip), `skip link ${colorScheme}`).toBeGreaterThanOrEqual(4.5);

            await page.locator('#pricing button[aria-pressed]').nth(1).click();
            const badge = page.locator('#pricing p[data-active]');
            await expect(badge).toBeVisible();
            await expect.poll(() => badge.evaluate((element) => element.getAnimations().length)).toBe(0);
            expect.soft(await contrast(badge), `annual badge ${colorScheme}`).toBeGreaterThanOrEqual(4.5);
            await context.close();
        }
    });

    test(`${locale} a long hero title never widens or clips the hero on phones`, async ({ page }) => {
        for (const width of [320, 360, 390]) {
            await page.setViewportSize({ width, height: 800 });
            await page.goto(`/${locale}/`);
            // The markup of sections/letters.blade.php; HomepageTest covers where it splits.
            for (const parts of [['WordPress-', 'karbantartás', ' ', 'vállalkozásoknak'], ['Megszentségteleníthetetlenségeskedéseitekért']]) {
                const box = await page.locator('#hero-title').evaluate((title, words) => {
                    title.innerHTML = words.map((word) => word === ' ' ? word : `<span class="hp-word">${[...word]
                        .map((letter) => `<span class="hp-letter" style="animation:none">${letter}</span>`).join('')}</span>`).join('');
                    const letters = [...title.querySelectorAll('.hp-letter')].map((letter) => letter.getBoundingClientRect());
                    const photo = document.querySelector('.hp-photo')!.getBoundingClientRect();

                    return { left: Math.min(...letters.map((r) => r.left)), right: Math.max(...letters.map((r) => r.right), photo.right) };
                }, parts);
                expect(box.left).toBeGreaterThanOrEqual(15);
                expect(box.right, `${parts.join('')} at ${width}px`).toBeLessThanOrEqual(width - 15);
            }
        }
    });

    test(`${locale} plan badges and the FAQ button stay inside their column, also with wider text`, async ({ page }) => {
        await page.goto(`/${locale}/`);
        // Fonts render a little wider on some systems, so the layout may not depend on an exact text width.
        for (const letterSpacing of ['normal', '0.04em', '0.12em']) {
            for (const width of [320, 390, 768, 800, 1024, 1440]) {
                await page.setViewportSize({ width, height: 900 });
                for (const [inner, outer] of [['#pricing article header span', 'header'], ['#faq > div > a', 'div']] as const) {
                    const over = await page.locator(inner).evaluateAll((elements, [selector, spacing]) => elements.map((element) => {
                        const parent = element.parentElement!.closest<HTMLElement>(selector)!;
                        parent.querySelectorAll<HTMLElement>('*').forEach((child) => { child.style.letterSpacing = spacing; });
                        const inside = parent.getBoundingClientRect().right - parseFloat(getComputedStyle(parent).paddingRight);

                        return Math.max(element.getBoundingClientRect().right - inside, element.scrollWidth - element.clientWidth);
                    }), [outer, letterSpacing] as const);
                    expect(over.length).toBeGreaterThan(0);
                    for (const value of over) expect(value, `${inner} at ${width}px, letter-spacing ${letterSpacing}`).toBeLessThanOrEqual(0.5);
                }
            }
        }
    });

    test(`${locale} a mobile menu link lands with the section just below the header`, async ({ browser }) => {
        for (const reducedMotion of ['no-preference', 'reduce'] as const) {
            const context = await browser.newContext({ reducedMotion, viewport: { width: 390, height: 844 }, baseURL: localBaseUrl?.origin });
            const page = await context.newPage();
            for (const id of ['pricing', 'faq']) {
                await page.goto('about:blank');
                await page.goto(`/${locale}/`);
                await page.locator('header button[x-ref="menuButton"]').click();
                await page.locator(`#mobile-menu nav a[href$="#${id}"]`).click();
                // Wait until the scroll has come to rest, then compare with the header's lower edge.
                await page.evaluate(() => new Promise<void>((resolve) => {
                    let last = -1;
                    let still = 0;
                    const timer = setInterval(() => {
                        still = scrollY === last && scrollY > 0 ? still + 1 : 0;
                        last = scrollY;
                        if (still > 5) { clearInterval(timer); resolve(); }
                    }, 100);
                }));
                const gap = await page.evaluate((target) => document.getElementById(target)!.getBoundingClientRect().top
                    - document.querySelector('header')!.getBoundingClientRect().bottom, id);
                expect(gap, `${id} ${reducedMotion}`).toBeGreaterThanOrEqual(0);
                expect(gap, `${id} ${reducedMotion}`).toBeLessThan(40);
            }
            await context.close();
        }
    });

    test(`${locale} a closed mobile menu stays closed when timers run late`, async ({ page }) => {
        // On a busy phone timers fire after the animation frame; the menu must not come back then.
        await page.addInitScript(() => {
            const original = window.setTimeout;
            window.setTimeout = ((run: TimerHandler, delay = 0, ...rest: unknown[]) => original(run, delay + 150, ...rest)) as typeof window.setTimeout;
        });
        await page.setViewportSize({ width: 390, height: 844 });
        await page.goto(`/${locale}/`);
        const menuButton = page.locator('header button[x-ref="menuButton"]');
        const menu = page.locator('#mobile-menu');
        await expect.poll(() => page.locator('header[x-data]').evaluate((element) => '_x_dataStack' in element)).toBe(true);
        for (let round = 0; round < 3; round += 1) {
            await menuButton.press('Enter');
            await expect(menu).toBeVisible();
            await page.keyboard.press('Escape');
            await page.waitForTimeout(400);
            await expect(menu).toBeHidden();
        }
    });

    test(`${locale} without JavaScript the FAQ answers and annual prices are readable`, async ({ browser }) => {
        const context = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 390, height: 844 }, baseURL: localBaseUrl?.origin });
        const page = await context.newPage();
        await page.goto(`/${locale}/`);
        await expect(page.locator('#faq [role="region"]:visible')).toHaveCount(8);
        await expect(page.locator('#pricing [data-price="annual"]:visible')).toHaveCount(6);
        await expect(page.locator('#pricing [data-price="monthly"]:visible')).toHaveCount(6);
        await expect(page.locator('[data-needs-js]:visible')).toHaveCount(0);
        await context.close();
    });

    test(`${locale} hero introduces no layout shift (synthetic, single headless run)`, async ({ page }, testInfo) => {
        await page.addInitScript(() => {
            (window as unknown as { __cls: number }).__cls = 0;
            new PerformanceObserver((list) => {
                for (const entry of list.getEntries() as unknown as Array<{ value: number; hadRecentInput: boolean }>) {
                    if (!entry.hadRecentInput) (window as unknown as { __cls: number }).__cls += entry.value;
                }
            }).observe({ type: 'layout-shift', buffered: true });
        });
        await page.setViewportSize({ width: 1440, height: 900 });
        await page.goto(`/${locale}/`);
        await page.waitForLoadState('networkidle');
        await page.waitForTimeout(500);
        const cls = await page.evaluate(() => (window as unknown as { __cls: number }).__cls);
        testInfo.annotations.push({ type: 'synthetic-cls', description: String(cls) });
        expect(cls).toBeLessThan(0.1);
    });
}

for (const locale of ['en', 'hu'] as const) {
    test(`${locale} FAQ: eight questions, keyboard accordion and contact CTA`, async ({ page }) => {
        await page.setViewportSize({ width: 390, height: 844 });
        await page.goto(`/${locale}/`);

        const faq = page.locator('section#faq');
        const buttons = faq.locator('h3 > button[aria-controls]');
        await expect(buttons).toHaveCount(8);
        await expect(faq.locator('h2')).toHaveCount(1);

        const first = buttons.first();
        await first.scrollIntoViewIfNeeded();
        await first.focus();
        await expect(first).toHaveAttribute('aria-expanded', 'false');
        await page.keyboard.press('Enter');
        await expect(first).toHaveAttribute('aria-expanded', 'true');
        const panel = faq.locator(`#${await first.getAttribute('aria-controls')}`);
        await expect(panel).toBeVisible();
        await page.keyboard.press('Space');
        await expect(first).toHaveAttribute('aria-expanded', 'false');
        await expect(panel).toBeHidden();

        const cta = faq.getByRole('link', { name: locale === 'en' ? "Have questions? Let's talk!" : 'Kérdésed van? Beszéljük meg!' });
        await expect(cta).toBeVisible();
        await expect(cta).toHaveAttribute('href', /contact|mailto:/);
        const order = await page.evaluate(() => {
            const last = document.querySelector('#faq-8-button')!;
            const link = [...document.querySelectorAll('#faq a')].pop()!;
            return last.compareDocumentPosition(link) & Node.DOCUMENT_POSITION_FOLLOWING;
        });
        expect(order).toBeTruthy();

        await cta.focus();
        const focus = await cta.evaluate((element) => {
            const style = getComputedStyle(element);
            return { visible: element.matches(':focus-visible'), style: style.outlineStyle, width: style.outlineWidth };
        });
        expect(focus.visible).toBe(true);
        expect(focus.style).not.toBe('none');
        expect(focus.width).not.toBe('0px');

        const sizes = await page.evaluate(() => ({ document: document.documentElement.scrollWidth, viewport: document.documentElement.clientWidth }));
        expect(sizes.document).toBeLessThanOrEqual(sizes.viewport);
    });
}
