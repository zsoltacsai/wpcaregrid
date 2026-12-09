import { expect, test, type Page } from '@playwright/test';

/**
 * Owner notifications web app on a phone-sized screen (docs/OWNER_NOTIFICATIONS.md): the alerts list, the settings
 * switches, the push registration flow and the device list. The browser's push stack is faked in the page, so the
 * browser never contacts a push service. "Send test" does make the SERVER post to the fake endpoint's host
 * (fcm.googleapis.com): run the server with outbound HTTPS blocked (for example HTTPS_PROXY=http://127.0.0.1:9);
 * the spec then expects the failed result. Not part of CI (like the other owner specs): it needs a running application and an Owner.
 *
 * Expects an Owner without saved notification settings or devices, and two open incidents (one critical).
 *
 *   E2E_BASE_URL=http://127.0.0.1:8099 E2E_OWNER_EMAIL=... E2E_OWNER_PASSWORD=... npx playwright test tests/e2e/owner-notifications.spec.ts
 */
const BASE = process.env.E2E_BASE_URL ?? '';
const OWNER_EMAIL = process.env.E2E_OWNER_EMAIL ?? '';
const OWNER_PASSWORD = process.env.E2E_OWNER_PASSWORD ?? '';
const localLaunchOptions = process.env.M16_BROWSER_EXECUTABLE
    ? { launchOptions: { executablePath: process.env.M16_BROWSER_EXECUTABLE } }
    : {};

test.use({ baseURL: BASE, viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, ...localLaunchOptions });
test.skip(!BASE || !OWNER_EMAIL || !OWNER_PASSWORD, 'E2E_BASE_URL, E2E_OWNER_EMAIL and E2E_OWNER_PASSWORD are required');

// 65-byte uncompressed point and 16-byte auth secret, base64url (what subscription.toJSON() produces).
const P256DH = Buffer.concat([Buffer.from([4]), Buffer.alloc(64, 2)]).toString('base64url');
const AUTH = Buffer.alloc(16, 3).toString('base64url');

async function fakePushStack(page: Page): Promise<void> {
    await page.addInitScript(({ p256dh, auth }) => {
        let permission = 'default';
        const registration = {
            pushManager: {
                getSubscription: async () => null,
                subscribe: async () => ({
                    toJSON: () => ({ endpoint: 'https://fcm.googleapis.com/fcm/send/e2e-device', expirationTime: null, keys: { p256dh, auth } }),
                }),
            },
        };
        Object.defineProperty(window, 'Notification', {
            configurable: true,
            value: { get permission() { return permission; }, requestPermission: async () => { permission = 'granted'; return permission; } },
        });
        Object.defineProperty(navigator, 'serviceWorker', {
            configurable: true,
            value: { register: async () => registration, ready: Promise.resolve(registration) },
        });
    }, { p256dh: P256DH, auth: AUTH });
}

async function signIn(page: Page): Promise<void> {
    await page.goto('/owner/login');
    await page.locator('input[name="email"]').fill(OWNER_EMAIL);
    await page.locator('input[name="password"]').fill(OWNER_PASSWORD);
    await page.locator('form button[type="submit"]').last().click();
    await page.waitForURL(/\/owner\/?$/);
}

test('alerts list and bottom navigation on a phone', async ({ page }) => {
    await signIn(page);
    await page.goto('/owner/notifications/alerts');

    await expect(page.getByTestId('alerts-list')).toBeVisible();
    await expect(page.locator('article[data-severity="critical"]').first()).toBeVisible();
    await expect(page.locator('[data-incident]')).toHaveCount(2);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);

    await page.getByRole('navigation', { name: 'Notifications' }).getByRole('link', { name: 'Settings' }).click();
    await expect(page).toHaveURL(/\/owner\/notifications\/preferences$/);
});

test('switches, critical lock, unreachable warning, push registration, test and removal', async ({ page }) => {
    await fakePushStack(page);
    await signIn(page);
    await page.goto('/owner/notifications/preferences');

    const warningEmail = page.getByTestId('toggle-warning-email');
    await expect(warningEmail).toBeChecked();
    await expect(page.getByTestId('toggle-critical-email')).toBeDisabled(); // the last critical channel stays on

    // Warning has e-mail only: switching it off leaves no channel, and the page says so.
    await warningEmail.uncheck();
    await expect(page.getByRole('status')).toContainText('Saved');
    await expect(page.getByTestId('unreachable-warning')).toBeVisible();
    await warningEmail.check();
    await expect(page.getByTestId('unreachable-warning')).toBeHidden();

    // Push is registered only from a click, and the device shows up.
    await expect(page.getByTestId('send-test')).toBeDisabled();
    await page.getByTestId('enable-push').click();
    await expect(page.getByTestId('device-list').locator('li')).toHaveCount(1);
    // The settings were saved before, so the device does not switch anything on by itself: the Owner does.
    await expect(page.getByTestId('toggle-critical-push')).not.toBeChecked();
    await page.getByTestId('toggle-critical-push').check();
    await expect(page.getByTestId('toggle-critical-push')).toBeChecked();
    await expect(page.getByTestId('toggle-critical-email')).toBeEnabled(); // with two channels, either may go

    // The fake device cannot receive anything; the page reports that instead of claiming success.
    await page.getByTestId('send-test').click();
    await expect(page.getByRole('status')).toContainText('could not be delivered');

    await page.getByRole('button', { name: 'Remove' }).click();
    await expect(page.getByTestId('device-list').locator('li')).toHaveCount(0);
});
