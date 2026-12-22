import { mountPrivateAuthFragment } from './private-auth-fragment';
import Alpine from 'alpinejs';
import ownerNotifications from './components/owner-notifications';
import { mountCustomerBackupDownloads } from './components/customer-backup-download';

// Remove private link fragments before application widgets mount.
mountPrivateAuthFragment();

Alpine.data('ownerNotifications', ownerNotifications);

window.Alpine = Alpine;
Alpine.start();

mountCustomerBackupDownloads();
