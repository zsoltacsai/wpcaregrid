<?php

namespace App\Console\Commands\Notifications;

use Illuminate\Console\Command;
use Minishlink\WebPush\VAPID;

final class GenerateVapidKeys extends Command
{
    protected $signature = 'webpush:generate-vapid-keys';

    protected $description = 'Generate a VAPID key pair for Owner Web Push (prints the private key once, to stdout only)';

    public function handle(): int
    {
        $keys = VAPID::createVapidKeys();

        // The notes go to stderr so that stdout holds only the two env lines.
        $this->getOutput()->getErrorStyle()->warning([
            'The private key is shown ONCE. It is not stored, logged or written to a file.',
            'Put both lines into the server environment (never into the repository). Changing the key pair invalidates every existing push subscription.',
        ]);
        $this->line('VAPID_PUBLIC_KEY='.$keys['publicKey']);
        $this->line('VAPID_PRIVATE_KEY='.$keys['privateKey']);

        return self::SUCCESS;
    }
}
