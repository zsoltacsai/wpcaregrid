/*
 * WP CareGrid notifications: service worker.
 * It only receives Web Push and opens the link of a clicked notification. There is deliberately no fetch handler
 * and no cache: nothing about the Owner area is ever stored or served offline.
 */
'use strict';

const FALLBACK_URL = '/owner/notifications/alerts';

self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (event) => event.waitUntil(self.clients.claim()));

/**
 * Only a path on this origin that stays under /owner/ is ever opened. The value is resolved like the browser would
 * resolve it, so '..' segments, encoded dots, backslashes, '//host', 'javascript:' and 'data:' cannot leave the area.
 */
function safeUrl(value) {
    if (typeof value !== 'string' || !value.startsWith('/owner/') || value.length > 512) {
        return FALLBACK_URL;
    }
    let url;
    try {
        url = new URL(value, self.location.origin);
    } catch (error) {
        return FALLBACK_URL;
    }
    if (url.origin !== self.location.origin || !url.pathname.startsWith('/owner/')) {
        return FALLBACK_URL;
    }
    return url.pathname + url.search;
}

self.addEventListener('push', (event) => {
    let data = {};
    try {
        data = event.data ? event.data.json() : {};
    } catch (error) {
        data = {};
    }
    const title = typeof data.title === 'string' && data.title !== '' ? data.title.slice(0, 120) : 'WP CareGrid';
    const body = typeof data.body === 'string' ? data.body.slice(0, 240) : '';

    // iOS requires every push to show a notification.
    event.waitUntil(self.registration.showNotification(title, {
        body,
        icon: '/owner/notifications/icons/icon-192.png',
        badge: '/owner/notifications/icons/icon-192.png',
        data: { url: safeUrl(data.url) },
    }));
});

self.addEventListener('notificationclick', (event) => {
    event.notification.close();
    const target = new URL(safeUrl(event.notification.data && event.notification.data.url), self.location.origin).href;

    event.waitUntil((async () => {
        const windows = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
        for (const client of windows) {
            if (client.url === target && 'focus' in client) {
                return client.focus();
            }
        }
        return self.clients.openWindow(target);
    })());
});
