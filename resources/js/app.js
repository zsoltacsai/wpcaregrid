import { mountPrivateAuthFragment } from './private-auth-fragment';
import Alpine from 'alpinejs';
import pricingTable from './components/pricing-table';
import ownerNotifications from './components/owner-notifications';
import { mountCustomerBackupDownloads } from './components/customer-backup-download';
import { mountMarketingAnalytics } from './marketing-analytics';
import { mountGraphiteWave } from './components/graphite-wave';

// Remove private link fragments before application widgets or analytics mount.
mountPrivateAuthFragment();

Alpine.data('pricingTable', pricingTable);
Alpine.data('ownerNotifications', ownerNotifications);

window.Alpine = Alpine;
Alpine.start();

mountMarketingAnalytics();
mountGraphiteWave();
mountCustomerBackupDownloads();
