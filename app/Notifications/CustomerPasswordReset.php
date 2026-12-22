<?php

namespace App\Notifications;

use Illuminate\Auth\Notifications\ResetPassword;
use Illuminate\Bus\Queueable;
use Illuminate\Contracts\Queue\ShouldBeEncrypted;
use Illuminate\Contracts\Queue\ShouldQueue;
use Illuminate\Notifications\Messages\MailMessage;
use Illuminate\Support\Facades\Lang;

/**
 * Localized copy for Laravel's existing password reset broker notification. Queued, so the answer to "forgot password" takes
 * the same time whether or not the address has an account; encrypted, because the job carries the token.
 */
final class CustomerPasswordReset extends ResetPassword implements ShouldBeEncrypted, ShouldQueue
{
    use Queueable;

    public function __construct(#[\SensitiveParameter] string $token, private readonly string $mailLocale)
    {
        parent::__construct($token);

        // The framework's own mail template (closing line, link help) follows the notification locale.
        $this->locale($mailLocale);
    }

    protected function resetUrl($notifiable)
    {
        if (config('marketing_release.profile') === 'production_owner') {
            return route('password.reset.fragment').'#token='.rawurlencode($this->token)
                .'&email='.rawurlencode($notifiable->getEmailForPasswordReset());
        }

        return parent::resetUrl($notifiable);
    }

    protected function buildMailMessage($url): MailMessage
    {
        $locale = $this->mailLocale;
        $expiry = config('auth.passwords.'.config('auth.defaults.passwords').'.expire');

        return (new MailMessage)
            ->subject(Lang::get('emails.password_reset.subject', [], $locale))
            ->greeting(Lang::get('emails.password_reset.greeting', [], $locale))
            ->line(Lang::get('emails.password_reset.intro', [], $locale))
            ->action(Lang::get('emails.password_reset.action', [], $locale), $url)
            ->line(Lang::get('emails.password_reset.expiry', ['count' => $expiry], $locale))
            ->line(Lang::get('emails.password_reset.ignore', [], $locale));
    }
}
