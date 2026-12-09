// Owner notifications web app (docs/OWNER_NOTIFICATIONS.md): settings, push registration, test push.
// Same-origin requests only. The VAPID private key never reaches the browser; only the public key does.

const SETTINGS_URL = '/owner/notifications/settings';
const SUBSCRIPTIONS_URL = '/owner/notifications/push-subscriptions';
const TEST_URL = '/owner/notifications/push-test';
const SW_URL = '/owner/notifications/sw.js';
const SW_SCOPE = '/owner/notifications/';
export const SEVERITIES = ['critical', 'warning', 'info'];

/** True when a subscription's applicationServerKey (ArrayBuffer) equals the current key. */
export function sameKey(existing, key) {
    if (!existing) return true; // unknown (browser does not expose it): keep the subscription
    const a = new Uint8Array(existing);
    return a.length === key.length && a.every((v, i) => v === key[i]);
}

/** base64url public key -> the Uint8Array pushManager.subscribe() wants. */
export function urlBase64ToUint8Array(value) {
    const padded = `${value}${'='.repeat((4 - (value.length % 4)) % 4)}`.replace(/-/g, '+').replace(/_/g, '/');
    const raw = atob(padded);
    return Uint8Array.from(raw, (char) => char.charCodeAt(0));
}

/** A short device label from the user agent; never more than the platform family. */
export function deviceLabel(userAgent) {
    if (/iPhone|iPad|iPod/i.test(userAgent)) return 'iPhone/iPad';
    if (/Android/i.test(userAgent)) return 'Android';
    if (/Macintosh/i.test(userAgent)) return 'Mac';
    if (/Windows/i.test(userAgent)) return 'Windows';
    if (/Linux/i.test(userAgent)) return 'Linux';
    return 'Browser';
}

export function isIos(userAgent, maxTouchPoints = 0) {
    return /iPhone|iPad|iPod/i.test(userAgent) || (/Macintosh/i.test(userAgent) && maxTouchPoints > 1);
}

/** The PUT of the settings goes out as the browser form override the release gate accepts (POST + _method=PUT). */
export function settingsBody(preferences, token) {
    const body = new URLSearchParams();
    body.set('_token', token);
    body.set('_method', 'PUT');
    for (const severity of SEVERITIES) {
        body.set(`${severity}_email`, preferences[severity].email ? '1' : '0');
        body.set(`${severity}_push`, preferences[severity].push ? '1' : '0');
    }
    return body;
}

/** What the browser can do right now, as a state the page explains in words. */
export function pushSupport(env) {
    const ios = isIos(env.userAgent, env.maxTouchPoints);
    if (ios && !env.standalone) return 'ios_not_installed';
    if (!env.hasServiceWorker || !env.hasPushManager || !env.hasNotification) return 'unsupported';
    if (env.permission === 'denied') return 'denied';
    return 'ready';
}

export default function ownerNotifications(config = {}) {
    return {
        loading: true,
        busy: false,
        error: '',
        notice: '',
        pushConfigured: false,
        publicKey: config.publicKey || null,
        preferences: Object.fromEntries(SEVERITIES.map((s) => [s, { email: true, push: false }])),
        devices: [],
        unreachable: [],
        messages: config.messages || {},
        unreachableLabels() {
            return this.unreachable.map((s) => this.messages.severity?.[s] || s).join(', ');
        },
        support: 'ready',
        permission: 'default',

        async init() {
            this.readEnvironment();
            await this.load();
        },

        readEnvironment() {
            this.permission = typeof Notification === 'undefined' ? 'unsupported' : Notification.permission;
            this.support = pushSupport({
                userAgent: navigator.userAgent,
                maxTouchPoints: navigator.maxTouchPoints || 0,
                standalone: window.navigator.standalone === true || window.matchMedia('(display-mode: standalone)').matches,
                hasServiceWorker: 'serviceWorker' in navigator,
                hasPushManager: 'PushManager' in window,
                hasNotification: typeof Notification !== 'undefined',
                permission: this.permission,
            });
        },

        token() {
            return document.querySelector('meta[name="csrf-token"]')?.getAttribute('content') || '';
        },

        apply(state) {
            this.preferences = state.preferences;
            this.devices = state.devices;
            this.unreachable = state.unreachable_severities;
            this.pushConfigured = state.push.configured;
            this.publicKey = state.push.public_key;
        },

        async request(url, options = {}) {
            const response = await fetch(url, {
                credentials: 'same-origin',
                redirect: 'manual',
                ...options,
                headers: { Accept: 'application/json', 'X-Requested-With': 'XMLHttpRequest', ...(options.headers || {}) },
            });
            const data = await response.json().catch(() => ({}));
            if (!response.ok) {
                const error = new Error(data.message || `HTTP ${response.status}`);
                error.status = response.status;
                throw error;
            }
            return data;
        },

        async load() {
            this.loading = true;
            try {
                this.apply(await this.request(SETTINGS_URL));
            } catch (error) {
                this.error = config.messages?.load_failed || 'Could not load the settings.';
            } finally {
                this.loading = false;
            }
        },

        /** Critical must keep one channel: the last active one of the pair cannot be switched off. */
        locked(severity, channel) {
            if (severity !== 'critical') return false;
            const other = channel === 'email' ? 'push' : 'email';
            return this.preferences.critical[channel] && !this.preferences.critical[other];
        },

        async toggle(severity, channel) {
            if (this.locked(severity, channel) || this.busy) return;
            const next = JSON.parse(JSON.stringify(this.preferences));
            next[severity][channel] = !next[severity][channel];
            await this.save(next);
        },

        async save(next) {
            this.busy = true;
            this.error = '';
            this.notice = '';
            try {
                this.apply(await this.request(SETTINGS_URL, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
                    body: settingsBody(next, this.token()),
                }));
                this.notice = config.messages?.saved || 'Saved.';
            } catch (error) {
                this.error = error.message;
            } finally {
                this.busy = false;
            }
        },

        // Only ever called from a click: browsers (iOS in particular) refuse a permission prompt without a user gesture.
        async enablePush() {
            this.error = '';
            this.notice = '';
            this.readEnvironment();
            if (this.support !== 'ready' || !this.publicKey) return;
            this.busy = true;
            try {
                const permission = await Notification.requestPermission();
                this.permission = permission;
                if (permission !== 'granted') {
                    this.readEnvironment();
                    return;
                }
                const registration = await navigator.serviceWorker.register(SW_URL, { scope: SW_SCOPE });
                await navigator.serviceWorker.ready;
                const key = urlBase64ToUint8Array(this.publicKey);
                let subscription = await registration.pushManager.getSubscription();
                // A rotated VAPID key leaves a subscription the server can no longer reach: replace it.
                if (subscription && !sameKey(subscription.options?.applicationServerKey, key)) {
                    await subscription.unsubscribe();
                    subscription = null;
                }
                subscription = subscription || await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key });
                // toJSON(): base64url keys, the only encoding the server accepts.
                const body = { ...subscription.toJSON(), device_name: deviceLabel(navigator.userAgent) };
                this.apply(await this.request(SUBSCRIPTIONS_URL, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': this.token() },
                    body: JSON.stringify(body),
                }));
                this.notice = config.messages?.enabled || 'Push is enabled on this device.';
            } catch (error) {
                this.error = error.status === 409
                    ? (config.messages?.not_configured || 'Push is not configured on the server.')
                    : (error.message || 'Could not enable push.');
            } finally {
                this.busy = false;
            }
        },

        async removeDevice(id) {
            this.busy = true;
            this.error = '';
            try {
                this.apply(await this.request(`${SUBSCRIPTIONS_URL}/${encodeURIComponent(id)}/remove`, {
                    method: 'POST',
                    headers: { 'X-CSRF-TOKEN': this.token() },
                }));
            } catch (error) {
                this.error = error.message;
            } finally {
                this.busy = false;
            }
        },

        async sendTest() {
            this.busy = true;
            this.error = '';
            this.notice = '';
            try {
                const data = await this.request(TEST_URL, { method: 'POST', headers: { 'X-CSRF-TOKEN': this.token() } });
                this.apply(data);
                this.notice = data.result.sent > 0
                    ? (config.messages?.test_sent || 'Test sent.')
                    : (config.messages?.test_failed || 'The test could not be delivered to any device.');
            } catch (error) {
                this.error = error.status === 409
                    ? (config.messages?.not_configured || 'Push is not configured on the server.')
                    : error.message;
            } finally {
                this.busy = false;
            }
        },
    };
}
