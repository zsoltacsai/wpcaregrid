<?php

namespace App\Console\Commands;

use App\Auth\SessionRevoker;
use App\Models\User;
use App\Operator\Permission;
use App\Release\ProductionEnvironment;
use Illuminate\Console\Command;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Str;

/**
 * Create operators and set their permissions. There is no UI for this on
 * purpose: granting operator access is a server-side administrative act.
 *
 *   php artisan operator:user ops@wpcaregrid.com --name="Ops" --standard
 *   php artisan operator:user ops@wpcaregrid.com --grant=admin_access.full
 *   php artisan operator:user ops@wpcaregrid.com --revoke=backups.restore
 *   php artisan operator:user ops@wpcaregrid.com --disable
 *
 * On production (App\Release\ProductionEnvironment) only --disable runs: this command would create a
 * verified login and print its generated password, so it never creates or changes an operator there.
 */
class ManageOperator extends Command
{
    protected $signature = 'operator:user
        {email : Operator login email}
        {--name= : Display name for a new operator}
        {--grant=* : Permission to grant (repeatable)}
        {--revoke=* : Permission to revoke (repeatable)}
        {--standard : Grant every permission except admin_access.full}
        {--disable : Remove operator access from this login}';

    protected $description = 'Create an operator login or change its permissions';

    public function handle(): int
    {
        $email = mb_strtolower(trim((string) $this->argument('email')));
        $unknown = array_diff([...$this->option('grant'), ...$this->option('revoke')], Permission::values());

        if (! filter_var($email, FILTER_VALIDATE_EMAIL) || $unknown !== []) {
            $this->error('Invalid email or unknown permission. Permissions: '.implode(', ', Permission::values()));

            return self::FAILURE;
        }

        if (ProductionEnvironment::detected() && ! $this->option('disable')) {
            $this->error('Refused on production: operator:user only removes operator access here (--disable). No login was created or changed.');

            return self::FAILURE;
        }

        $user = User::where('email', $email)->first();

        if ($user?->customer()->exists()) {
            $this->error('This login belongs to a customer. Operators need their own login.');

            return self::FAILURE;
        }

        if ($user?->isOwner()) {
            $this->error('This login belongs to an owner. Operators need their own login.');

            return self::FAILURE;
        }

        if ($this->option('disable')) {
            if ($user) {
                DB::transaction(function () use ($user) {
                    $user->forceFill(['role' => null, 'operator_permissions' => null])->save();
                    app(SessionRevoker::class)->revoke($user);
                });
            }
            $this->info($user ? "Operator access removed from {$email}." : "No login {$email}.");

            return self::SUCCESS;
        }

        $password = null;
        if (! $user) {
            $password = Str::password(24);
            $user = new User(['name' => $this->option('name') ?: $email, 'email' => $email, 'password' => $password]);
            $user->forceFill(['email_verified_at' => now()]);
        }

        $permissions = collect($user->isOperator() ? $user->operator_permissions ?? [] : [])
            ->merge($this->option('standard') ? array_map(fn (Permission $p) => $p->value, Permission::standard()) : [])
            ->merge($this->option('grant'))
            ->diff($this->option('revoke'))
            ->unique()->sort()->values()->all();

        DB::transaction(function () use ($user, $permissions) {
            $user->forceFill(['role' => User::ROLE_OPERATOR, 'operator_permissions' => $permissions])->save();
            app(SessionRevoker::class)->revoke($user);
        });

        $this->info("Operator {$email}: ".($permissions ? implode(', ', $permissions) : 'no permissions'));
        if ($password && ! ProductionEnvironment::detected()) {
            // Shown once, never stored in plain text or logged. Never on production (refused above; checked again here).
            $this->warn("Initial password (shown once): {$password}");
        }

        return self::SUCCESS;
    }
}
