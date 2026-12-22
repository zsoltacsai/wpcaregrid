<?php

namespace Tests\Feature;

use App\Models\Customer;
use App\Notifications\CustomerPasswordReset;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Mail;
use Tests\TestCase;

/** The rendered mail, including the parts that come from Laravel's own template. */
final class PasswordResetMailLanguageTest extends TestCase
{
    use RefreshDatabase;

    public function test_the_whole_password_reset_mail_follows_the_saved_locale(): void
    {
        foreach ([
            ['locale' => 'hu', 'application' => 'en', 'seen' => ['Üdvözlettel,', 'gomb nem működik'], 'unseen' => ['Regards,', 'having trouble clicking', 'All rights reserved']],
            ['locale' => 'en', 'application' => 'hu', 'seen' => ['Regards,', 'having trouble clicking'], 'unseen' => ['Üdvözlettel,', 'gomb nem működik', 'Minden jog fenntartva']],
        ] as $case) {
            $user = Customer::factory()->withUser()->create()->user;
            $user->forceFill(['locale' => $case['locale']])->save();
            $this->app->setLocale($case['application']);
            $transport = Mail::mailer('array')->getSymfonyTransport();
            $transport->flush();

            $user->notifyNow(new CustomerPasswordReset('test-token', $case['locale']));

            $this->assertCount(1, $transport->messages());
            $message = $transport->messages()->first()->getOriginalMessage();
            foreach ([$message->getHtmlBody(), $message->getTextBody()] as $body) {
                $body = html_entity_decode((string) $body, ENT_QUOTES | ENT_HTML5);
                foreach ($case['seen'] as $text) {
                    $this->assertStringContainsString($text, $body);
                }
                foreach ($case['unseen'] as $text) {
                    $this->assertStringNotContainsString($text, $body);
                }
            }
        }
    }
}
