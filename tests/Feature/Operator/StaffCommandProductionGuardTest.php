<?php

namespace Tests\Feature\Operator;

use App\Models\User;
use App\Operator\Permission;
use App\Release\ProductionEnvironment;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Mail;
use Tests\TestCase;

/**
 * operator:user creates a verified login and prints its generated password. On production (the release profile's
 * identity, not APP_ENV alone) it only removes operator access; owner:user only emits the pinned owner's private link.
 */
class StaffCommandProductionGuardTest extends TestCase
{
    use RefreshDatabase;

    /** @return array<string, array<string, mixed>> */
    private static function productionIdentities(): array
    {
        return [
            'deployment production' => ['app.deployment_environment' => 'production'],
            'deployment unset' => ['app.deployment_environment' => null],
            'deployment empty' => ['app.deployment_environment' => ''],
            'production_owner profile' => ['app.deployment_environment' => 'testing', 'marketing_release.profile' => 'production_owner'],
            'production_owner eligible' => ['app.deployment_environment' => 'testing', 'marketing_release.production_owner_enabled' => true],
            // APP_ENV is not what decides: a production deployment identity with any APP_ENV is production.
            'deployment production, APP_ENV testing' => ['app.env' => 'testing', 'app.deployment_environment' => 'production'],
        ];
    }

    public function test_every_production_signal_is_detected(): void
    {
        foreach (self::productionIdentities() as $label => $config) {
            $this->refreshApplication();
            config($config);
            $this->assertTrue(ProductionEnvironment::detected(), $label);
        }
    }

    public function test_non_production_identities_are_not_production(): void
    {
        foreach (['testing', 'local', 'staging', 'staging_next'] as $deployment) {
            config(['app.deployment_environment' => $deployment, 'app.env' => 'production', 'marketing_release.profile' => 'marketing_only', 'marketing_release.production_owner_enabled' => false]);
            $this->assertFalse(ProductionEnvironment::detected(), $deployment);
        }
    }

    public function test_creating_an_operator_is_refused_on_production_and_no_password_is_printed(): void
    {
        foreach (self::productionIdentities() as $label => $config) {
            config($config);

            $this->artisan('operator:user', ['email' => 'new.ops@wpcaregrid.test', '--name' => 'New Ops', '--standard' => true])
                ->expectsOutputToContain('Refused on production')
                ->doesntExpectOutputToContain('Initial password')
                ->assertFailed();

            $this->assertFalse(User::where('email', 'new.ops@wpcaregrid.test')->exists(), $label);
        }
    }

    public function test_granting_or_revoking_is_refused_on_production(): void
    {
        $operator = User::factory()->operator([Permission::WebsitesView])->create(['email' => 'ops@wpcaregrid.test']);
        config(['app.deployment_environment' => 'production']);

        $this->artisan('operator:user', ['email' => 'ops@wpcaregrid.test', '--grant' => ['backups.restore']])->assertFailed();
        $this->artisan('operator:user', ['email' => 'ops@wpcaregrid.test', '--revoke' => ['websites.view']])->assertFailed();
        $this->artisan('operator:user', ['email' => 'ops@wpcaregrid.test', '--standard' => true])->assertFailed();

        $this->assertSame([Permission::WebsitesView->value], $operator->refresh()->operator_permissions);
    }

    public function test_disable_still_works_on_production(): void
    {
        $operator = User::factory()->operator([Permission::WebsitesView])->create(['email' => 'ops@wpcaregrid.test']);
        config(['marketing_release.profile' => 'production_owner', 'app.deployment_environment' => 'production']);

        $this->artisan('operator:user', ['email' => 'ops@wpcaregrid.test', '--disable' => true])
            ->doesntExpectOutputToContain('Initial password')
            ->assertSuccessful();

        $this->assertFalse($operator->refresh()->isOperator());
        $this->assertSame([], $operator->operatorPermissions());
    }

    public function test_non_production_behaviour_is_unchanged(): void
    {
        foreach (['testing', 'local', 'staging'] as $i => $deployment) {
            config(['app.deployment_environment' => $deployment, 'app.env' => $deployment === 'staging' ? 'production' : $deployment]);
            $email = "ops{$i}@wpcaregrid.test";

            $this->artisan('operator:user', ['email' => $email, '--standard' => true])
                ->expectsOutputToContain('Initial password (shown once)')
                ->assertSuccessful();
            $this->assertTrue(User::where('email', $email)->sole()->isOperator(), $deployment);
        }
    }

    public function test_owner_command_on_a_production_deployment_without_the_owner_profile_only_emits_the_pinned_owners_link(): void
    {
        Mail::fake();
        config(['app.deployment_environment' => 'production', 'marketing_release.profile' => 'marketing_only', 'marketing_release.production_owner_email' => 'owner@wpcaregrid.test']);

        $this->artisan('owner:user', ['email' => 'someone@wpcaregrid.test', '--link-only' => true])->assertFailed();
        $this->artisan('owner:user', ['email' => 'owner@wpcaregrid.test'])->assertFailed();
        $this->artisan('owner:user', ['email' => 'owner@wpcaregrid.test', '--link-only' => true, '--remove' => true])->assertFailed();
        $this->assertFalse(User::where('role', User::ROLE_OWNER)->exists());

        $this->artisan('owner:user', ['email' => 'owner@wpcaregrid.test', '--link-only' => true])
            ->expectsOutputToContain('Invitation link (shown once')
            ->assertSuccessful();
        $this->assertTrue(User::where('email', 'owner@wpcaregrid.test')->sole()->isOwner());
        Mail::assertNothingQueued();
    }
}
