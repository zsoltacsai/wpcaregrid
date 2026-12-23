<?php

namespace App\Models;

use App\Localization\Locales;
use App\Notifications\CustomerPasswordReset;
use App\Operator\Permission;
use App\Owner\OperatorAccounts;
use Database\Factories\UserFactory;
use Illuminate\Contracts\Auth\MustVerifyEmail;
use Illuminate\Database\Eloquent\Attributes\Fillable;
use Illuminate\Database\Eloquent\Attributes\Hidden;
use Illuminate\Database\Eloquent\Factories\HasFactory;
use Illuminate\Database\Eloquent\Relations\HasMany;
use Illuminate\Database\Eloquent\Relations\HasOne;
use Illuminate\Foundation\Auth\User as Authenticatable;
use Illuminate\Notifications\Notifiable;

#[Fillable(['name', 'email', 'password'])]
#[Hidden(['password', 'remember_token', 'operator_permissions'])]
/**
 * A login. The commercial side (billing, subscriptions, websites) lives on
 * Customer. Accounts are created after a confirmed payment and activated by
 * the customer setting a password, which also verifies the email address.
 *
 * Internal operators are logins with role "operator", no customer, and an
 * explicit permission list (never mass-assignable; set by operator:user or
 * the owner area). Disabling an operator keeps the permissions for later.
 *
 * Owners (role "owner") run the business: customers, operators, pricing and
 * content. They are not operators and hold no operator permissions.
 */
class User extends Authenticatable implements MustVerifyEmail
{
    /** @use HasFactory<UserFactory> */
    use HasFactory, Notifiable;

    public const ROLE_OPERATOR = 'operator';

    public const ROLE_OWNER = 'owner';

    /**
     * Get the attributes that should be cast.
     *
     * @return array<string, string>
     */
    protected function casts(): array
    {
        return [
            'email_verified_at' => 'datetime',
            'password' => 'hashed',
            'operator_permissions' => 'array',
            'operator_disabled_at' => 'datetime',
        ];
    }

    public function customer(): HasOne
    {
        return $this->hasOne(Customer::class);
    }

    /** Send reset links using this login's saved language, independent of request locale. */
    public function sendPasswordResetNotification($token): void
    {
        // The password broker is shared by customers and internal accounts.
        // The schema defines null role as customer; fail closed for every
        // internal, unexpected or ambiguous non-null role, even with a Customer.
        $isCustomerAccount = $this->role === null
            && ! $this->isOwner()
            && ! $this->isOperator()
            && $this->customer()->exists();

        $locale = $isCustomerAccount && Locales::isSupported($this->locale)
            ? $this->locale
            : ($isCustomerAccount ? Locales::default() : 'en');

        $this->notify(new CustomerPasswordReset($token, $locale));
    }

    /** @return list<string> verified Owner logins, the only addresses Owner notices go to */
    public static function verifiedOwnerEmails(): array
    {
        return self::query()->where('role', self::ROLE_OWNER)->whereNotNull('email_verified_at')->whereDoesntHave('customer')->orderBy('id')->pluck('email')->all();
    }

    public function legalDocumentAcceptances(): HasMany
    {
        return $this->hasMany(LegalDocumentAcceptance::class);
    }

    public function isOperator(): bool
    {
        return $this->role === self::ROLE_OPERATOR;
    }

    /** An operator who may sign in: not disabled, invitation accepted (email verified). */
    public function isActiveOperator(): bool
    {
        return $this->isOperator() && $this->operator_disabled_at === null && $this->hasVerifiedEmail();
    }

    public function isOwner(): bool
    {
        return $this->role === self::ROLE_OWNER;
    }

    /**
     * Only enabled operators have permissions, and only those explicitly granted. On production
     * (OperatorAccounts::sensitiveRefused()) a sensitive permission (restore, remediation, full admin) is never honoured,
     * also when it was stored before that rule existed: every gate and service asks here.
     */
    public function hasOperatorPermission(Permission $permission): bool
    {
        if (in_array($permission, OperatorAccounts::SENSITIVE, true) && OperatorAccounts::sensitiveRefused()) {
            return false;
        }

        return $this->isOperator() && $this->operator_disabled_at === null && in_array($permission->value, $this->operator_permissions ?? [], true);
    }

    /** @return list<Permission> */
    public function operatorPermissions(): array
    {
        return $this->isOperator()
            ? array_values(array_filter(array_map(fn ($value) => is_string($value) ? Permission::tryFrom($value) : null, $this->operator_permissions ?? [])))
            : [];
    }
}
