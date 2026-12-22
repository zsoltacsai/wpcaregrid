import assert from 'node:assert/strict';
import test from 'node:test';
import pricingTable from '../../resources/js/components/pricing-table.js';
import { validateMarketingEvent } from '../../resources/js/marketing-analytics-contract.js';

function selectAnnual(stacked) {
    const events = [];
    globalThis.window = { dispatchEvent: (event) => events.push(event.detail) };
    const table = pricingTable({
        productLines: ['wordpress', 'woocommerce'], productLine: 'wordpress', interval: 'monthly', currency: 'HUF', stacked,
    });
    table.setInterval('annual');
    table.setInterval('annual');
    delete globalThis.window;

    return events;
}

test('one click on the homepage switch reports one billing choice for both product lines', () => {
    const events = selectAnnual(true);
    assert.deepEqual(events, [{ billing_interval: 'annual' }]);
    assert.deepEqual(validateMarketingEvent('billing_cycle_selected', events[0]).parameters, { billing_interval: 'annual' });
});

test('the pricing page still names the selected product line', () => {
    assert.deepEqual(selectAnnual(false), [{ product_type: 'wordpress', billing_interval: 'annual' }]);
});

test('an unknown or malformed product line is still rejected', () => {
    for (const product_type of ['other', '', null, undefined]) {
        assert.equal(validateMarketingEvent('billing_cycle_selected', { product_type, billing_interval: 'annual' }), null);
    }
    assert.equal(validateMarketingEvent('plan_selected', { tier: 'basic', billing_interval: 'annual' }), null);
});
