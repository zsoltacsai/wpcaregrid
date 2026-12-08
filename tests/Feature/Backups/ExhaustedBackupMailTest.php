<?php

namespace Tests\Feature\Backups;

use App\Backups\Scheduling\ScheduledBackupPlanner;
use App\Mail\ScheduledBackupExhausted;
use App\Mail\ScheduledBackupExhaustedOwner;
use App\Models\User;
use App\Models\Website;
use App\Models\WebsiteEvent;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Facades\Mail;
use Tests\Concerns\CreatesBackups;
use Tests\TestCase;

class ExhaustedBackupMailTest extends TestCase
{
    use CreatesBackups, RefreshDatabase;

    private const WINDOW = 'daily:2026-12-07#3';

    protected function setUp(): void
    {
        parent::setUp();
        $this->setUpBackups();
        Mail::fake();
        Cache::flush();
    }

    protected function tearDown(): void
    {
        $this->tearDownBackups();
        parent::tearDown();
    }

    private function exhaust(Website $website, string $window = self::WINDOW): void
    {
        app(ScheduledBackupPlanner::class)->report($website, ['outcome' => ScheduledBackupPlanner::EXHAUSTED, 'detail' => $window]);
    }

    private function owner(): User
    {
        return User::factory()->create(['role' => User::ROLE_OWNER, 'email' => 'owner@owner.example', 'email_verified_at' => now()]);
    }

    public function test_nothing_is_sent_while_the_switch_is_off(): void
    {
        config(['mail.notices.backup_exhausted' => false]);
        $this->owner();
        $site = $this->backupReadySite();

        $this->exhaust($site['website']);

        Mail::assertNothingQueued();
        Mail::assertNothingSent();
        $this->assertSame(1, WebsiteEvent::where('website_id', $site['website']->id)->where('event', 'backup.schedule_exhausted')->count(), 'the activity row is written regardless');
    }

    public function test_the_switch_is_off_by_default(): void
    {
        $this->assertFalse(config('mail.notices.backup_exhausted'));
    }

    public function test_customer_and_owner_are_told_once_per_website_and_window(): void
    {
        config(['mail.notices.backup_exhausted' => true]);
        $this->owner();
        $site = $this->backupReadySite();
        $website = $site['website'];

        $this->exhaust($website);
        $this->exhaust($website);
        $this->exhaust($website);

        Mail::assertQueued(ScheduledBackupExhausted::class, 1);
        Mail::assertQueued(ScheduledBackupExhausted::class, fn ($m) => $m->hasTo($website->customer->email));
        Mail::assertQueued(ScheduledBackupExhaustedOwner::class, 1);
        Mail::assertQueued(ScheduledBackupExhaustedOwner::class, fn ($m) => $m->hasTo('owner@owner.example'));

        $this->exhaust($website, 'daily:2026-12-08#3');
        Mail::assertQueued(ScheduledBackupExhausted::class, 2);
    }

    public function test_the_customer_mail_uses_the_saved_language_and_the_owner_mail_is_english(): void
    {
        config(['mail.notices.backup_exhausted' => true]);
        $this->owner();
        $site = $this->backupReadySite();
        $website = $site['website'];
        $website->customer->user->forceFill(['locale' => 'hu'])->save();

        $this->exhaust($website->fresh());

        Mail::assertQueued(ScheduledBackupExhausted::class, function (ScheduledBackupExhausted $mail) {
            $html = $mail->render();

            return $mail->locale === 'hu'
                && str_contains($html, 'ütemezett mentése')
                && str_contains($html, 'daily:2026-12-07')
                && ! str_contains($html, '#3');
        });
        Mail::assertQueued(ScheduledBackupExhaustedOwner::class, fn ($m) => $m->locale === 'en' && str_contains($m->render(), 'used up its 3 attempts'));
    }

    public function test_a_customer_only_hears_about_their_own_website(): void
    {
        config(['mail.notices.backup_exhausted' => true]);
        $a = $this->backupReadySite('https://alpha-company.example')['website'];
        $b = $this->backupReadySite('https://beta-company.example')['website'];
        $this->assertNotSame($a->customer_id, $b->customer_id);

        $this->exhaust($a);

        Mail::assertQueued(ScheduledBackupExhausted::class, fn ($m) => $m->hasTo($a->customer->email) && ! $m->hasTo($b->customer->email));
        Mail::assertQueued(ScheduledBackupExhausted::class, function ($m) {
            $html = $m->render();

            return str_contains($html, 'alpha-company.example') && ! str_contains($html, 'beta-company.example');
        });
        $this->assertSame(0, WebsiteEvent::where('website_id', $b->id)->where('event', 'backup.schedule_exhausted')->count());
    }

    public function test_an_inactive_customer_is_not_mailed_but_the_owner_is(): void
    {
        config(['mail.notices.backup_exhausted' => true]);
        $this->owner();
        $website = $this->backupReadySite()['website'];
        $website->customer->forceFill(['active' => false])->save();

        $this->exhaust($website->fresh());

        Mail::assertNotQueued(ScheduledBackupExhausted::class);
        Mail::assertQueued(ScheduledBackupExhaustedOwner::class, 1);
    }

    public function test_a_mail_failure_never_breaks_the_run_and_logs_no_address(): void
    {
        config(['mail.notices.backup_exhausted' => true]);
        $website = $this->backupReadySite()['website'];
        Mail::shouldReceive('to')->andThrow(new \RuntimeException('smtp rejected '.$website->customer->email));
        Log::spy();

        $this->exhaust($website);

        Log::shouldHaveReceived('warning')->withArgs(function ($message, $context) use ($website) {
            return $message === 'Scheduled backup notice not queued.'
                && $context === ['website' => $website->uuid, 'exception' => \RuntimeException::class];
        })->once();
    }

    public function test_the_branded_theme_is_configured(): void
    {
        $this->assertSame('caregrid', config('mail.markdown.theme'));
        $html = (new ScheduledBackupExhausted($this->backupReadySite()['website'], 'daily:2026-12-07', 3))->render();
        $this->assertStringContainsString('#17212b', strtolower($html));
        $this->assertStringNotContainsString('Laravel', $html);
        $this->assertStringNotContainsString('gradient', $html);
    }
}
