<?php

namespace App\Console\Commands;

use App\Auth\StaffMfa;
use App\Models\User;
use App\Owner\AdminAudit;
use Illuminate\Console\Command;
use Illuminate\Support\Facades\Log;

/**
 * Remove the second-factor credential of one owner or operator login (lost device and lost
 * recovery codes). A server-side act only; the next sign-in enrols a new authenticator.
 *
 *   php artisan staff:mfa-reset person@example.com
 */
class ResetStaffMfa extends Command
{
    protected $signature = 'staff:mfa-reset {email : Owner or operator login email}';

    protected $description = 'Remove the MFA credential of an owner or operator login so it can be enrolled again';

    public function handle(): int
    {
        $user = User::query()->where('email', mb_strtolower(trim((string) $this->argument('email'))))
            ->whereIn('role', [User::ROLE_OWNER, User::ROLE_OPERATOR])->first();
        if ($user === null) {
            $this->error('No owner or operator login with that email.');

            return self::FAILURE;
        }
        $removed = StaffMfa::reset($user); // also signs this login out everywhere and clears its lockout
        if ($removed) {
            if ($user->isOwner()) {
                AdminAudit::record(null, 'owner.mfa_reset', 'owner', (string) $user->id);
            } else {
                Log::info('Operator MFA reset.', ['operator' => $user->id]);
            }
        }
        $this->info($removed ? 'MFA credential removed; the next sign-in enrols a new authenticator.' : 'This login had no MFA credential.');

        return self::SUCCESS;
    }
}
