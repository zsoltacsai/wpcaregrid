import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readPrivateAuthFragment, mountPrivateAuthFragment } from '../../resources/js/private-auth-fragment.js';
test('credentials stay in form fields and are removed from the visible URL', () => {
    const token = { value: '' }, email = { value: '' };
    const calls = [];
    const document = { querySelector: () => ({ querySelector: selector => selector.includes('token') ? token : email }) };
    const window = { location: { hash: '#token=' + 'a'.repeat(64) + '&email=owner%40example.com', pathname: '/staff/activate', search: '' }, history: { replaceState: (...args) => calls.push(args) } };
    mountPrivateAuthFragment(document, window);
    assert.equal(token.value, 'a'.repeat(64)); assert.equal(email.value, 'owner@example.com'); assert.equal(email.readOnly, true);
    assert.deepEqual(calls, [[null, '', '/staff/activate']]);
});
test('missing, duplicate, malformed and control-character credentials refuse', () => {
    for (const hash of ['', '#token=bad&email=owner@example.com', '#token=' + 'a'.repeat(64) + '&token=' + 'b'.repeat(64) + '&email=owner@example.com', '#token=' + 'a'.repeat(64) + '&email=x%0Ay']) assert.equal(readPrivateAuthFragment(hash), null);
});
test('invalid fragments are erased and submission stays disabled', () => {
    const button = { disabled: false }, token = { value: 'stale' };
    const document = { querySelector: () => ({ querySelector: selector => selector.includes('token') ? token : {}, querySelectorAll: () => [button] }) };
    let clean;
    mountPrivateAuthFragment(document, { location: { hash: '#token=bad', pathname: '/reset-password', search: '' }, history: { replaceState: (_, __, value) => clean = value } });
    assert.equal(clean, '/reset-password'); assert.equal(token.value, ''); assert.equal(button.disabled, true);
});
test('ordinary marketing pages are untouched', () => {
    mountPrivateAuthFragment({ querySelector: () => null }, { get location() { throw new Error('ordinary pages must not inspect credentials'); } });
});
