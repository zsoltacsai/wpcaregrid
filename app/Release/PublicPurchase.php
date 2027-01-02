<?php

namespace App\Release;

use App\Backups\ServiceEndRetention;
use App\Legal\LegalDocumentCatalog;
use App\Platform\DisasterRecovery\PlatformBackupExpiry;
use App\Privacy\AccountClosing;
use App\Privacy\ShortRetention;
use Throwable;

/**
 * Public self-service purchase on production (docs/PUBLIC_PURCHASE.md). Everything here is off by default.
 *
 * Three separate switches, each read strictly:
 *  - PRODUCTION_CUSTOMER_PORTAL_OPEN: every activated customer may use the portal, not only invited e-mails. It is separate
 *    from the sale on purpose: closing the sale must never lock out customers who have already paid.
 *  - PRODUCTION_PUBLIC_CHECKOUT_ENABLED: anyone may start a checkout, but only while problems() is empty.
 *  - PRODUCTION_FOREIGN_SALES_ENABLED: billing countries other than Hungary may be charged live money. It also binds invited buyers.
 *
 * None of them opens a path by itself: ProductionOwnerProfile and ProductionPilot still run first. There is no public
 * registration; the account is created by the signed Stripe webhook after payment.
 */
final class PublicPurchase
{
    private const REQUIRED_DOCUMENTS = ['terms_of_service' => 'terms', 'privacy_notice' => 'privacy', 'cookie_notice' => 'cookies', 'dpa' => 'dpa'];

    public function __construct(
        private readonly ProductionPilot $pilot,
        private readonly BackupSchedulerGate $backups,
        private readonly LegalDocumentCatalog $legal,
        private readonly ServiceEndRetention $serviceEnd,
        private readonly ShortRetention $shortRetention,
        private readonly PlatformBackupExpiry $platformBackups,
        private readonly AccountClosing $accounts,
    ) {}

    public function requested(): bool
    {
        return config('marketing_release.production_public_checkout_enabled') === true;
    }

    /** May anyone start a checkout right now? */
    public function open(): bool
    {
        return $this->requested() && $this->problems() === [];
    }

    /** Is the purchase open to someone who sees prices in this currency? Decides the plan buttons and the texts next to them. */
    public function openInCurrency(string $currency): bool
    {
        return $this->open() && ($currency === 'HUF' || $this->allowsForeignBuyers());
    }

    public function portalOpen(): bool
    {
        return config('marketing_release.production_customer_portal_open') === true && $this->pilot->enabled();
    }

    /** Are the public withdrawal and termination forms reachable here? Used to show their links. */
    public function withdrawalFormReachable(): bool
    {
        return match (config('marketing_release.profile', 'marketing_only')) {
            'production_owner' => $this->portalOpen(),
            'marketing_only' => false,
            default => true,
        };
    }

    /** Live money from another billing country needs its own approval; test mode and other profiles are not restricted. */
    public function allowsCountry(string $country): bool
    {
        return strtoupper(trim($country)) === 'HU' || $this->allowsForeignBuyers();
    }

    public function allowsForeignBuyers(): bool
    {
        return config('marketing_release.profile') !== 'production_owner'
            || ! $this->pilot->stripeLiveApproved()
            || config('marketing_release.production_foreign_sales_enabled') === true;
    }

    /** @return list<string> fixed reason codes, never values */
    public function problems(): array
    {
        $problems = [];
        if (! $this->pilot->enabled()) {
            $problems[] = 'pilot_closed';
        }
        if (! $this->pilot->stripeLiveApproved()) {
            $problems[] = 'stripe_not_live';
        }
        if (! $this->portalOpen()) {
            $problems[] = 'customer_portal_closed';
        }
        // The plans promise scheduled backups, so a stranger's site must be covered without anyone listing it first.
        if (($denial = $this->backups->denial()) !== null) {
            $problems[] = 'backup_scheduler_'.$denial;
        } elseif ($this->backups->websiteUuids() !== null) {
            $problems[] = 'backup_scheduler_limited_to_list';
        }
        // The terms promise that backups are deleted after the contract ends.
        if (! $this->serviceEnd->enabled()) {
            $problems[] = 'backup_deletion_after_service_end_off';
        }
        // The privacy notice names how long technical data is kept.
        if (! $this->shortRetention->enabled()) {
            $problems[] = 'short_data_retention_off';
        }
        // It also promises that accounts are closed and anonymised after the contract.
        if (! $this->accounts->enabled()) {
            $problems[] = 'account_closing_off';
        }
        // It also promises at most 12 months for the copies of the platform database.
        if (! $this->platformBackups->enabled()) {
            $problems[] = 'platform_backup_expiry_off';
        }
        // Invoices are issued by hand for now: the Owner must hear about every payment.
        if (config('mail.notices.owner_payment') !== true) {
            $problems[] = 'owner_payment_notice_off';
        }

        return [...$problems, ...$this->legalProblems()];
    }

    /** @return list<string> */
    private function legalProblems(): array
    {
        $problems = [];
        try {
            foreach (array_keys((array) config('localization.locales')) as $locale) {
                foreach (self::REQUIRED_DOCUMENTS as $type => $code) {
                    $document = $this->legal->current($type, (string) $locale);
                    if ($document === null) {
                        $problems[] = $code.'_missing_'.$locale;
                    } elseif (in_array($type, LegalDocumentCatalog::CHECKOUT_TYPES, true) && $document->acceptance_mode !== 'acceptance_required_before_checkout') {
                        $problems[] = $code.'_acceptance_not_required_'.$locale;
                    }
                }
            }
        } catch (Throwable) {
            return ['legal_documents_unreadable'];
        }

        return $problems;
    }
}
