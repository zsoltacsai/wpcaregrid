<?php

namespace App\Console\Commands;

use App\Billing\LinkReconciliationMarkers;
use Illuminate\Console\Command;

class LinkBillingMarkers extends Command
{
    protected $signature = 'stripe:markers:link {--limit=100}';

    protected $description = 'Find the invoice and customer of refunds and disputes that arrived without them';

    public function handle(LinkReconciliationMarkers $links): int
    {
        $result = $links->run((int) $this->option('limit'));
        $this->line('Checked: '.$result['checked'].', linked: '.$result['linked'].', failed: '.$result['failed']);

        return $result['failed'] > 0 ? self::FAILURE : self::SUCCESS;
    }
}
