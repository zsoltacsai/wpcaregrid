/*
 * Public pages (layouts/marketing). The consoles load app.js; this entry holds
 * only what the public pages use.
 */
import { mountPrivateAuthFragment } from './private-auth-fragment';
import Alpine from 'alpinejs';
import pricingTable from './components/pricing-table';
import { startAlpine } from './components/staged-alpine';
import { mountMarketingAnalytics } from './marketing-analytics';
import { mountThemeToggle } from './components/theme-toggle';
import { mountDeferredSections } from './components/deferred-sections';
import { mountHomeMotion } from './components/home-motion';

// Remove private link fragments before application widgets or analytics mount.
mountPrivateAuthFragment();

Alpine.data('pricingTable', pricingTable);

window.Alpine = Alpine;
startAlpine(Alpine);

mountMarketingAnalytics();
mountThemeToggle();
mountHomeMotion();
mountDeferredSections();
