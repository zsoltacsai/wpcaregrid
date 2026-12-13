<?php

namespace Tests\Feature\Operator;

use App\Models\UpdateVerification;
use App\Models\WebsiteEvent;
use App\Models\WebsiteJob;
use App\Operator\Permission;
use App\Operator\Refusal;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Tests\Concerns\OperatesConsole;
use Tests\TestCase;

/** A manual functional check recorded after an installed update (level functional_manual, #592 PR-6). */
class UpdateVerificationTest extends TestCase
{
    use OperatesConsole, RefreshDatabase;

    private const PLUGIN = ['kind' => 'plugin', 'target' => 'akismet/akismet.php', 'offered_version' => '5.4'];

    protected function setUp(): void
    {
        parent::setUp();
        $this->setUpBackups(['manual' => true, 'restore' => true, 'pre_update_backup' => false]);
        config(['backup.restore.enabled' => true]);
    }

    protected function tearDown(): void
    {
        $this->tearDownBackups();
        parent::tearDown();
    }

    /** @return array{0: array, 1: WebsiteJob} */
    private function updateJob(string $status = 'success', string $code = 'PLUGIN_UPDATED'): array
    {
        $site = $this->consoleSite();
        $this->asOperator();
        $this->post(route('operator.websites.updates.store', $site['website']), self::PLUGIN)->assertSessionHas('status');
        $job = WebsiteJob::sole();
        $this->pollJobs($site);
        $this->reportJob($site, $job->refresh(), $status, $code, [])->assertSuccessful();

        return [$site, $job->refresh()];
    }

    private function url(array $site, WebsiteJob $job): string
    {
        return route('operator.websites.updates.verification', [$site['website'], $job->uuid]);
    }

    public function test_a_passed_check_is_stored_audited_and_shown_without_the_note_to_the_customer(): void
    {
        [$site, $job] = $this->updateJob();

        $this->post($this->url($site, $job), ['checks' => ['homepage' => 'passed', 'login' => 'passed', 'contact_form' => ''], 'note' => 'internal: checked on staging copy'])
            ->assertSessionHas('status', __('operator.updates.verify_recorded'));

        $row = UpdateVerification::sole();
        $this->assertSame('functional_manual', $row->kind);
        $this->assertSame('passed', $row->result);
        // MySQL JSON columns do not keep key order, so compare as sets.
        $this->assertEquals(['homepage' => 'passed', 'login' => 'passed'], $row->checks);
        $this->assertSame($job->id, $row->website_job_id);
        $audit = WebsiteEvent::where('event', 'update.manual_check')->sole();
        $this->assertEquals(['job' => $job->uuid, 'check_result' => 'passed', 'checked' => 'homepage,login'], $audit->data);
        $this->assertStringNotContainsString('internal', json_encode($audit->data));
        // The job result itself is untouched.
        $this->assertSame('success', $job->refresh()->status->value);
        $this->get(route('operator.websites.show', $site['website']))->assertOk()->assertSee(__('operator.updates.verify_last'));
    }

    public function test_one_failed_item_makes_the_check_failed(): void
    {
        [$site, $job] = $this->updateJob();

        $this->post($this->url($site, $job), ['checks' => ['homepage' => 'passed', 'woo_checkout' => 'failed']]);

        $this->assertSame('failed', UpdateVerification::sole()->result);
    }

    public function test_a_later_check_is_a_new_row_never_an_edit(): void
    {
        [$site, $job] = $this->updateJob();

        $this->post($this->url($site, $job), ['checks' => ['homepage' => 'failed']]);
        $this->post($this->url($site, $job), ['checks' => ['homepage' => 'passed']]);

        $this->assertSame(['failed', 'passed'], UpdateVerification::orderBy('id')->pluck('result')->all());
    }

    public function test_a_recorded_check_cannot_be_edited_or_deleted_through_the_model(): void
    {
        [$site, $job] = $this->updateJob();
        $this->post($this->url($site, $job), ['checks' => ['homepage' => 'failed']]);
        $row = UpdateVerification::sole();

        foreach ([fn () => $row->update(['result' => 'passed']), fn () => $row->delete()] as $change) {
            try {
                $change();
                $this->fail('the model allowed a change');
            } catch (\LogicException) {
            }
        }
        $this->assertSame('failed', UpdateVerification::sole()->result);
    }

    public function test_nothing_chosen_or_unknown_items_record_nothing(): void
    {
        [$site, $job] = $this->updateJob();

        $this->post($this->url($site, $job), ['checks' => ['homepage' => '']])->assertSessionHas('operator_error', Refusal::flash('NO_CHECKS_RECORDED'));
        $this->post($this->url($site, $job), ['checks' => ['run_php' => 'passed']])->assertSessionHas('operator_error', Refusal::flash('NO_CHECKS_RECORDED'));
        $this->post($this->url($site, $job), ['checks' => ['homepage' => 'maybe']])->assertSessionHasErrors();

        $this->assertSame(0, UpdateVerification::count());
        $this->assertSame(0, WebsiteEvent::where('event', 'update.manual_check')->count());
    }

    public function test_a_failed_update_cannot_get_a_check(): void
    {
        [$site, $job] = $this->updateJob('failed', 'PLUGIN_UPDATE_FAILED');

        $this->post($this->url($site, $job), ['checks' => ['homepage' => 'passed']])->assertSessionHas('operator_error', Refusal::flash('UPDATE_NOT_VERIFIABLE'));

        $this->assertSame(0, UpdateVerification::count());
    }

    public function test_another_websites_job_is_refused(): void
    {
        [$site, $job] = $this->updateJob();
        $other = $this->consoleSite('https://other-customer.example');

        $this->post(route('operator.websites.updates.verification', [$other['website'], $job->uuid]), ['checks' => ['homepage' => 'passed']])
            ->assertSessionHas('operator_error', Refusal::flash('UPDATE_NOT_VERIFIABLE'));

        $this->assertSame(0, UpdateVerification::count());
    }

    public function test_it_needs_the_updates_run_permission(): void
    {
        [$site, $job] = $this->updateJob();
        $this->asOperator([Permission::WebsitesView, Permission::UpdatesView]);

        $this->post($this->url($site, $job), ['checks' => ['homepage' => 'passed']])->assertForbidden();

        $this->assertSame(0, UpdateVerification::count());
    }
}
