/**
 * Pricing table state: selected product line (tab) and billing interval.
 *
 * All prices are rendered server-side from the pricing catalogue; this
 * component only toggles which ones are visible. On the homepage (`stacked`) both
 * product lines are visible and there are no tabs.
 */
export default function pricingTable({ productLines, productLine, interval, currency, stacked = false }) {
    return {
        productLines,
        productLine,
        interval,
        currency,

        selectProductLine(key) {
            if (this.productLines.includes(key)) {
                this.productLine = key;
            }
        },

        setInterval(interval) {
            if (!['monthly', 'annual'].includes(interval) || interval === this.interval) {
                return;
            }
            this.interval = interval;
            // One choice, one event. The homepage switch covers both product lines, so it names none.
            window.dispatchEvent(new CustomEvent('caregrid:billing-cycle-selected', {
                detail: { ...(stacked ? {} : { product_type: this.productLine }), billing_interval: interval },
            }));
        },

        /** Arrow/Home/End navigation between tabs, per the WAI-ARIA tabs pattern. */
        onTabKeydown(event) {
            const index = this.productLines.indexOf(this.productLine);
            const last = this.productLines.length - 1;
            const target = {
                ArrowRight: index === last ? 0 : index + 1,
                ArrowLeft: index === 0 ? last : index - 1,
                Home: 0,
                End: last,
            }[event.key];

            if (target === undefined) {
                return;
            }

            event.preventDefault();
            this.productLine = this.productLines[target];
            this.$nextTick(() => {
                this.$root.querySelector(`[data-tab="${this.productLine}"]`)?.focus();
            });
        },
    };
}
