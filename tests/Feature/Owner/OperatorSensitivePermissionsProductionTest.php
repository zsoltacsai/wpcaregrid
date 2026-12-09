<?php

namespace Tests\Feature\Owner;

use App\Mail\StaffInvitation;
use App\Models\AdminAuditEvent;
use App\Models\User;
use App\Operator\Permission;
use App\Owner\OperatorAccounts;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\Gate;
use Illuminate\Support\Facades\Mail;
use Illuminate\Validation\ValidationException;
use Tests\Concerns\ActsAsOwner;
use Tests\TestCase;

/**
 * On production (the production_owner profile or any production deployment identity) the SENSITIVE operator
 * permissions (restore, remediation, full admin) can never be granted from the owner area: not by an invitation, a
 * confirmed permission change, a resent invitation or re-enabling an operator who holds one. Elsewhere unchanged.
 */
class OperatorSensitivePermissionsProductionTest extends TestCase
{
    use ActsAsOwner, RefreshDatabase;

    /** @return array<string, array<string, mixed>> */
    private static function productionIdentities(): array
    {
        return [
            'production_owner profile' => ['marketing_release.profile' => 'production_owner', 'marketing_release.production_owner_email' => 'owner@wpcaregrid.test'],
            'deployment production' => ['app.deployment_environment' => 'production'],
            'deployment alias prod' => ['app.deployment_environment' => 'prod'],
        ];
    }

    private const SENSITIVE = ['backups.restore', 'security.remediate', 'admin_access.full'];

    protected function setUp(): void
    {
        parent::setUp();
        Mail::fake();
    }

    private function production(array $config): User
    {
        $owner = User::where('email', 'owner@wpcaregrid.test')->first() ?? $this->owner(['email' => 'owner@wpcaregrid.test']);
        $this->actingAs($owner, 'owner');
        config(['marketing_release.profile' => 'marketing_only', 'app.deployment_environment' => 'testing']);
        config($config);
        $this->assertTrue(OperatorAccounts::sensitiveRefused());

        return $owner;
    }

    public function test_the_list_is_the_existing_sensitive_set(): void
    {
        $this->assertSame([Permission::BackupsRestore, Permission::SecurityRemediate, Permission::AdminAccessFull], OperatorAccounts::SENSITIVE);
    }

    public function test_an_invitation_with_a_sensitive_permission_is_refused_even_when_confirmed(): void
    {
        foreach (self::productionIdentities() as $label => $config) {
            $this->production($config);
            foreach (self::SENSITIVE as $i => $sensitive) {
                Cache::flush();
                $email = "sensitive{$i}@wpcaregrid.test";
                $this->post(route('owner.operators.store'), [
                    'name' => 'Sensitive', 'email' => $email, 'permissions' => ['websites.view', $sensitive], 'confirm_sensitive' => '1',
                ])->assertSessionHasErrors('permissions');

                $this->assertFalse(User::where('email', $email)->exists(), "{$label}: {$sensitive}");
            }
        }
        Mail::assertNothingQueued();
        $refusal = AdminAuditEvent::where('event', 'operator.sensitive_permission_refused')->latest('id')->first();
        $this->assertSame(['action' => 'invite', 'permissions' => ['admin_access.full']], $refusal->data);
        $this->assertSame('owner', $refusal->actor_type);
        $this->assertSame(0, AdminAuditEvent::where('event', 'operator.invited')->count());
    }

    public function test_backup_download_needs_the_confirmation_on_production_and_can_then_be_granted(): void
    {
        foreach (self::productionIdentities() as $label => $config) {
            $this->production($config);
            $operator = User::factory()->operator([Permission::WebsitesView])->create();
            Cache::flush();

            $this->put(route('owner.operators.permissions', $operator), ['permissions' => ['websites.view', 'backups.download']])
                ->assertSessionHasErrors('confirm_sensitive');
            $this->assertSame(['websites.view'], $operator->refresh()->operator_permissions, $label);

            Cache::flush();
            $this->put(route('owner.operators.permissions', $operator), ['permissions' => ['websites.view', 'backups.download'], 'confirm_sensitive' => '1'])
                ->assertSessionHasNoErrors();
            $this->assertEqualsCanonicalizing(['backups.download', 'websites.view'], $operator->refresh()->operator_permissions, $label);
            $this->assertTrue($operator->hasOperatorPermission(Permission::BackupsDownload), $label.': honoured on production');
        }
    }

    public function test_an_invitation_without_sensitive_permissions_still_works_on_production(): void
    {
        $this->production(['app.deployment_environment' => 'production']);

        $this->post(route('owner.operators.store'), ['name' => 'Reader', 'email' => 'reader@wpcaregrid.test', 'permissions' => ['websites.view', 'backups.view']])
            ->assertSessionHasNoErrors();

        $this->assertSame(['backups.view', 'websites.view'], User::where('email', 'reader@wpcaregrid.test')->sole()->operator_permissions);
    }

    public function test_a_permission_change_cannot_grant_or_keep_a_sensitive_permission(): void
    {
        foreach (self::productionIdentities() as $label => $config) {
            $this->production($config);
            $operator = User::factory()->operator([Permission::WebsitesView])->create();
            foreach (self::SENSITIVE as $sensitive) {
                Cache::flush();
                $this->put(route('owner.operators.permissions', $operator), ['permissions' => ['websites.view', $sensitive], 'confirm_sensitive' => '1'])
                    ->assertSessionHasErrors('permissions');
                $this->assertSame(['websites.view'], $operator->refresh()->operator_permissions, "{$label}: {$sensitive}");
            }

            // An operator who already holds one (granted before) cannot keep it through a save either.
            $legacy = User::factory()->operator([Permission::WebsitesView, Permission::BackupsRestore])->create();
            Cache::flush();
            $this->put(route('owner.operators.permissions', $legacy), ['permissions' => ['websites.view', 'backups.restore', 'backups.view']])
                ->assertSessionHasErrors('permissions');
            $this->assertEqualsCanonicalizing(['backups.restore', 'websites.view'], $legacy->refresh()->operator_permissions);

            // Removing it is allowed.
            Cache::flush();
            $this->put(route('owner.operators.permissions', $legacy), ['permissions' => ['websites.view']])->assertSessionHasNoErrors();
            $this->assertSame(['websites.view'], $legacy->refresh()->operator_permissions);
        }
        $this->assertSame(0, AdminAuditEvent::where('event', 'operator.permissions_changed')->whereJsonContains('data->granted', 'admin_access.full')->count());
    }

    public function test_the_service_refuses_directly_too(): void
    {
        $owner = $this->production(['marketing_release.profile' => 'production_owner']);
        $accounts = app(OperatorAccounts::class);
        $operator = User::factory()->operator([Permission::WebsitesView])->create();

        foreach ([
            fn () => $accounts->invite('X', 'x@wpcaregrid.test', [Permission::SecurityRemediate], $owner),
            fn () => $accounts->setPermissions($operator, [Permission::WebsitesView, Permission::AdminAccessFull], $owner),
        ] as $call) {
            try {
                $call();
                $this->fail('A sensitive permission was granted on production.');
            } catch (ValidationException $e) {
                $this->assertArrayHasKey('permissions', $e->errors());
            }
        }
        $this->assertFalse(User::where('email', 'x@wpcaregrid.test')->exists());
        $this->assertSame(['websites.view'], $operator->refresh()->operator_permissions);
    }

    public function test_resending_an_invitation_that_would_activate_a_sensitive_permission_is_refused(): void
    {
        $this->production(['app.deployment_environment' => 'production']);
        $pending = User::factory()->operator([Permission::WebsitesView, Permission::AdminAccessFull])->create();
        $pending->forceFill(['email_verified_at' => null])->save();

        $this->post(route('owner.operators.invitation', $pending))->assertSessionHasErrors('invitation');

        Mail::assertNothingQueued();
        $this->assertSame(0, AdminAuditEvent::where('event', 'operator.invitation_resent')->count());
        $this->assertSame('resend', AdminAuditEvent::where('event', 'operator.sensitive_permission_refused')->sole()->data['action']);
    }

    public function test_re_enabling_an_operator_who_holds_a_sensitive_permission_is_refused(): void
    {
        $this->production(['app.deployment_environment' => 'production']);
        $operator = User::factory()->operator([Permission::WebsitesView, Permission::SecurityRemediate])->create();
        $operator->forceFill(['operator_disabled_at' => now()])->save();

        $this->post(route('owner.operators.enable', $operator))->assertSessionHasErrors('operator');

        $this->assertNotNull($operator->refresh()->operator_disabled_at);
        $this->assertSame(0, AdminAuditEvent::where('event', 'operator.enabled')->count());
    }

    public function test_a_sensitive_permission_held_from_before_is_not_honoured_on_production(): void
    {
        $legacy = User::factory()->operator(Permission::cases())->create();
        foreach (self::productionIdentities() as $label => $config) {
            $this->production($config);
            foreach (Permission::cases() as $permission) {
                $sensitive = in_array($permission, OperatorAccounts::SENSITIVE, true);
                $this->assertSame(! $sensitive, $legacy->hasOperatorPermission($permission), "{$label}: {$permission->value}");
                $this->assertSame(! $sensitive, Gate::forUser($legacy)->allows($permission->gate()), "{$label}: gate {$permission->value}");
            }
            // The stored value is untouched (the owner sees it and removes it with a permission save).
            $this->assertEqualsCanonicalizing(Permission::values(), $legacy->refresh()->operator_permissions);
        }

        config(['marketing_release.profile' => 'marketing_only', 'app.deployment_environment' => 'testing']);
        foreach (Permission::cases() as $permission) {
            $this->assertTrue($legacy->hasOperatorPermission($permission), "non-production: {$permission->value}");
        }
    }

    public function test_send_invitation_checks_production_itself(): void
    {
        $owner = $this->production(['app.deployment_environment' => 'production']);
        $accounts = app(OperatorAccounts::class);
        $legacy = User::factory()->operator([Permission::WebsitesView, Permission::AdminAccessFull])->create();
        $legacy->forceFill(['email_verified_at' => null])->save();
        $disabled = User::factory()->operator([Permission::WebsitesView])->create();
        $disabled->forceFill(['email_verified_at' => null, 'operator_disabled_at' => now()])->save();
        $customerLogin = User::factory()->create();

        foreach ([[$legacy, $owner], [$legacy, null], [$disabled, $owner], [$customerLogin, $owner], [$owner, $owner]] as $i => [$user, $actor]) {
            try {
                $accounts->sendInvitation($user, $actor);
                $this->fail("case {$i}: an invitation was sent");
            } catch (ValidationException $e) {
                $this->assertArrayHasKey('invitation', $e->errors(), "case {$i}");
            }
        }
        Mail::assertNothingQueued();
        $refusals = AdminAuditEvent::where('event', 'operator.sensitive_permission_refused')->orderBy('id')->get();
        $this->assertSame([['action' => 'send', 'permissions' => ['admin_access.full']], ['action' => 'send', 'permissions' => ['admin_access.full']]], $refusals->pluck('data')->all());
        $this->assertSame(['owner', 'system'], $refusals->pluck('actor_type')->all());

        // On the production_owner profile only a pinned e-mail receives one; the refusal row has no address.
        config(['marketing_release.profile' => 'production_owner', 'marketing_release.production_operator_emails' => 'pinned@wpcaregrid.test']);
        $unpinned = User::factory()->operator([Permission::WebsitesView])->create(['email' => 'stranger@wpcaregrid.test', 'email_verified_at' => null]);
        try {
            $accounts->sendInvitation($unpinned, $owner);
            $this->fail('an unpinned e-mail received an invitation');
        } catch (ValidationException $e) {
            $this->assertArrayHasKey('invitation', $e->errors());
        }
        $refused = AdminAuditEvent::where('event', 'operator.invitation_refused')->sole();
        $this->assertSame(['action' => 'send', 'reason' => 'not_pinned'], $refused->data);
        $this->assertStringNotContainsString('stranger', json_encode($refused->getAttributes(), JSON_THROW_ON_ERROR));
        Mail::assertNothingQueued();

        $pinned = User::factory()->operator([Permission::WebsitesView])->create(['email' => 'pinned@wpcaregrid.test', 'email_verified_at' => null]);
        $accounts->sendInvitation($pinned, $owner);
        Mail::assertQueued(StaffInvitation::class, fn (StaffInvitation $mail) => $mail->hasTo('pinned@wpcaregrid.test'));
    }

    public function test_non_production_behaviour_is_unchanged(): void
    {
        foreach (['testing', 'local', 'staging', 'staging_next'] as $i => $deployment) {
            $this->asOwner();
            config(['app.deployment_environment' => $deployment, 'marketing_release.profile' => 'marketing_only']);
            $this->assertFalse(OperatorAccounts::sensitiveRefused(), $deployment);

            Cache::flush();
            $this->post(route('owner.operators.store'), ['name' => 'X', 'email' => "ops{$i}@wpcaregrid.test", 'permissions' => ['admin_access.full']])
                ->assertSessionHasErrors('confirm_sensitive');
            Cache::flush();
            $this->post(route('owner.operators.store'), ['name' => 'X', 'email' => "ops{$i}@wpcaregrid.test", 'permissions' => ['admin_access.full'], 'confirm_sensitive' => '1'])
                ->assertSessionHasNoErrors();
            $this->assertSame(['admin_access.full'], User::where('email', "ops{$i}@wpcaregrid.test")->sole()->operator_permissions, $deployment);
        }
        $this->assertSame(0, AdminAuditEvent::where('event', 'operator.sensitive_permission_refused')->count());
    }
}
