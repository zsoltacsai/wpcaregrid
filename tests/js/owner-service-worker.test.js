import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';

import { sameKey } from '../../resources/js/components/owner-notifications.js';

const ORIGIN = 'https://owner.example.test';
const FALLBACK = '/owner/notifications/alerts';

/** Runs resources/owner-pwa/sw.js against a stub ServiceWorkerGlobalScope. */
function load() {
    const handlers = {};
    const opened = [];
    const shown = [];
    const self = {
        location: { origin: ORIGIN },
        addEventListener: (type, fn) => { handlers[type] = fn; },
        skipWaiting: () => {},
        clients: {
            claim: async () => {},
            matchAll: async () => [],
            openWindow: async (url) => { opened.push(url); },
        },
        registration: { showNotification: async (title, options) => { shown.push({ title, options }); } },
    };
    vm.runInNewContext(readFileSync(new URL('../../resources/owner-pwa/sw.js', import.meta.url), 'utf8'), { self, URL, console });

    return {
        async click(url) {
            let pending;
            await handlers.notificationclick({ notification: { close() {}, data: { url } }, waitUntil: (p) => { pending = p; } });
            await pending;
            return opened.pop();
        },
        async push(payload) {
            let pending;
            handlers.push({ data: { json: () => payload }, waitUntil: (p) => { pending = p; } });
            await pending;
            return shown.pop();
        },
        handlers,
    };
}

test('the service worker registers only push and click handling', () => {
    const { handlers } = load();
    assert.deepEqual(Object.keys(handlers).sort(), ['activate', 'install', 'notificationclick', 'push']);
});

test('a clicked notification opens only paths under /owner/ on this origin', async () => {
    const sw = load();
    assert.equal(await sw.click('/owner/notifications/alerts'), ORIGIN + '/owner/notifications/alerts');
    assert.equal(await sw.click('/owner/monitoring?x=1'), ORIGIN + '/owner/monitoring?x=1');
});

test('anything else falls back to the alerts list', async () => {
    const sw = load();
    const bad = [
        'https://evil.test/owner/x', '//evil.test/owner/x', 'javascript:alert(1)', 'data:text/html,x', 'http://evil.test',
        '/owner/../x', '/owner/%2e%2e/x', '/owner/%2E%2E/x', '/owner/.%2e/x', '/owner/..%2fx', '/owner/./../../x',
        '/owner/\\evil.test', '/owner\\..\\x', '\\owner\\x', '/ownerx', '/owner', '/', '', 'owner/x', ' /owner/x',
        '/owner//evil.test', '/owner/\t../x', '/owner/\n../x',
        null, undefined, 5, {}, ['/owner/x'], '/owner/' + 'a'.repeat(600),
    ];
    for (const value of bad) {
        const opened = await sw.click(value);
        assert.ok(
            opened === ORIGIN + FALLBACK || (typeof opened === 'string' && new URL(opened).origin === ORIGIN && new URL(opened).pathname.startsWith('/owner/')),
            `unsafe target for ${JSON.stringify(value)}: ${opened}`,
        );
    }
    // The ones that resolve outside /owner/ must be exactly the fallback.
    for (const value of ['/owner/../x', '/owner/%2e%2e/x', '/owner/./../../x', 'https://evil.test/owner/x', '//evil.test/owner/x', 'javascript:alert(1)', '/', null]) {
        assert.equal(await sw.click(value), ORIGIN + FALLBACK, String(value));
    }
});

test('a push always shows a notification with a safe target and capped text', async () => {
    const sw = load();
    const shown = await sw.push({ title: 'T'.repeat(500), body: 'B'.repeat(500), url: 'https://evil.test/' });
    assert.equal(shown.title.length, 120);
    assert.equal(shown.options.body.length, 240);
    assert.equal(shown.options.data.url, FALLBACK);
    assert.equal((await sw.push({})).title, 'WP CareGrid');
});

test('a rotated VAPID key is detected by comparing the subscription key', () => {
    const key = new Uint8Array([1, 2, 3]);
    assert.equal(sameKey(new Uint8Array([1, 2, 3]).buffer, key), true);
    assert.equal(sameKey(new Uint8Array([1, 2, 4]).buffer, key), false);
    assert.equal(sameKey(new Uint8Array([1, 2]).buffer, key), false);
    assert.equal(sameKey(null, key), true);
});
