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
            // Fail-closed: anything that is not exactly a known non-production name is production.
            'alias prod' => ['app.env' => 'testing', 'app.deployment_environment' => 'prod'],
            'alias live' => ['app.env' => 'testing', 'app.deployment_environment' => 'live'],
            'case Production' => ['app.env' => 'testing', 'app.deployment_environment' => 'Production'],
            'whitespace production' => ['app.env' => 'testing', 'app.deployment_environment' => ' production '],
        ];
    }

    /** @return list<mixed> deployment identities that must count as production */
    private static function productionDeploymentLiterals(): array
    {
        return [null, '', ' ', 'production', 'Production', 'PRODUCTION', ' production ', "production\n", 'prod', 'live', 'main',
            'Staging', 'STAGING', ' staging', 'staging ', 'staging-next', 'Testing', 'testing ', 'Local', 'dev', 'development',
            'ci', 'unknown', 'false', '0', 0, false, true, []];
    }

    public function test_every_deployment_literal_except_the_four_known_names_is_production(): void
    {
        config(['marketing_release.profile' => 'marketing_only', 'marketing_release.production_owner_enabled' => false, 'app.env' => 'testing']);
        foreach (self::productionDeploymentLiterals() as $value) {
            config(['app.deployment_environment' => $value]);
            $this->assertTrue(ProductionEnvironment::detected(), var_export($value, true));
        }
        foreach (['testing', 'local', 'staging', 'staging_next'] as $value) {
            config(['app.deployment_environment' => $value]);
            $this->assertFalse(ProductionEnvironment::detected(), $value);
        }
        $this->assertSame(['testing', 'local', 'staging', 'staging_next'], ProductionEnvironment::NON_PRODUCTION_DEPLOYMENTS);
    }

    public function test_the_production_owner_profile_is_production_whatever_the_deployment_says(): void
    {
        foreach (['testing', 'local', 'staging', 'staging_next'] as $value) {
            config(['app.deployment_environment' => $value, 'marketing_release.profile' => 'production_owner']);
            $this->assertTrue(ProductionEnvironment::detected(), $value);
        }
    }

    public function test_an_alias_deployment_identity_cannot_create_an_operator_or_lift_the_owner_pin(): void
    {
        Mail::fake();
        foreach (['prod', 'live', 'Production', ' production '] as $i => $value) {
            config(['app.deployment_environment' => $value, 'app.env' => 'production', 'marketing_release.profile' => 'marketing_only',
                'marketing_release.production_owner_enabled' => false, 'marketing_release.production_owner_email' => 'owner@wpcaregrid.test']);

            $this->artisan('operator:user', ['email' => "alias{$i}.ops@wpcaregrid.test", '--standard' => true])
                ->doesntExpectOutputToContain('Initial password')
                ->assertFailed();
            $this->assertFalse(User::where('email', "alias{$i}.ops@wpcaregrid.test")->exists(), var_export($value, true));

            $this->artisan('owner:user', ['email' => "other{$i}@wpcaregrid.test", '--link-only' => true])->assertFailed();
            $this->assertFalse(User::where('email', "other{$i}@wpcaregrid.test")->exists());
        }
        Mail::assertNothingQueued();
    }

    public function test_owner_command_on_named_non_production_stacks_is_unchanged(): void
    {
        Mail::fake();
        foreach (['local', 'staging', 'staging_next'] as $i => $deployment) {
            config(['app.deployment_environment' => $deployment, 'marketing_release.profile' => 'marketing_only', 'marketing_release.production_owner_enabled' => false]);

            $this->artisan('owner:user', ['email' => "owner{$i}@wpcaregrid.test"])
                ->expectsOutputToContain('Invitation link (shown once')
                ->assertSuccessful();
            $this->assertTrue(User::where('email', "owner{$i}@wpcaregrid.test")->sole()->isOwner(), $deployment);
        }
        Mail::assertQueuedCount(3);
    }

    public function test_every_production_signal_is_detected(): void
    {
        foreach (self::productionIdentities() as $label => $config) {
            config(['marketing_release.profile' => 'marketing_only', 'marketing_release.production_owner_enabled' => false, 'app.deployment_environment' => 'testing']);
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
            config(['marketing_release.profile' => 'marketing_only', 'marketing_release.production_owner_enabled' => false, 'app.deployment_environment' => 'testing']);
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
