import assert from 'node:assert/strict';
import test from 'node:test';

import ownerNotifications, { deviceLabel, isIos, pushSupport, settingsBody, urlBase64ToUint8Array } from '../../resources/js/components/owner-notifications.js';

test('the VAPID public key is decoded from base64url', () => {
    // 0xfb 0xff 0xbe in base64url is "-_--"
    assert.deepEqual([...urlBase64ToUint8Array('-_--')], [0xfb, 0xff, 0xbe]);
    assert.deepEqual([...urlBase64ToUint8Array('AQI')], [1, 2]); // unpadded
});

test('device labels name only the platform family', () => {
    assert.equal(deviceLabel('Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X)'), 'iPhone/iPad');
    assert.equal(deviceLabel('Mozilla/5.0 (Linux; Android 14; Pixel 8)'), 'Android');
    assert.equal(deviceLabel('something else'), 'Browser');
});

test('iOS is detected, including iPadOS that reports as a Mac', () => {
    assert.equal(isIos('Mozilla/5.0 (iPhone; CPU iPhone OS 17_4)', 5), true);
    assert.equal(isIos('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)', 5), true);
    assert.equal(isIos('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)', 0), false);
});

test('push support explains the iOS install requirement before anything else', () => {
    const base = { userAgent: 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_4)', maxTouchPoints: 5, standalone: false, hasServiceWorker: true, hasPushManager: true, hasNotification: true, permission: 'default' };
    assert.equal(pushSupport(base), 'ios_not_installed');
    assert.equal(pushSupport({ ...base, standalone: true }), 'ready');
    assert.equal(pushSupport({ ...base, standalone: true, permission: 'denied' }), 'denied');
    assert.equal(pushSupport({ ...base, standalone: true, hasPushManager: false }), 'unsupported');
    assert.equal(pushSupport({ ...base, userAgent: 'Mozilla/5.0 (X11; Linux x86_64)', maxTouchPoints: 0, standalone: false }), 'ready');
});

test('the settings go out as the POST + _method=PUT form override with every flag', () => {
    const preferences = {
        critical: { email: true, push: true },
        warning: { email: false, push: true },
        info: { email: true, push: false },
    };
    const body = settingsBody(preferences, 'tok');
    assert.equal(body.get('_method'), 'PUT');
    assert.equal(body.get('_token'), 'tok');
    assert.equal(body.get('critical_email'), '1');
    assert.equal(body.get('warning_email'), '0');
    assert.equal(body.get('info_push'), '0');
    assert.equal([...body.keys()].length, 8);
});

test('the last critical channel cannot be switched off', () => {
    const component = ownerNotifications();
    component.preferences.critical = { email: true, push: false };
    assert.equal(component.locked('critical', 'email'), true);
    assert.equal(component.locked('critical', 'push'), false);
    component.preferences.critical = { email: true, push: true };
    assert.equal(component.locked('critical', 'email'), false);
    assert.equal(component.locked('warning', 'email'), false);
});
