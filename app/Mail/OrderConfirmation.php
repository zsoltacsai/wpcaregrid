<?php

namespace App\Mail;

use App\Content\HtmlSanitizer;
use App\Localization\Locales;
use App\Models\CheckoutIntent;
use App\Models\LegalDocumentVersion;
use App\Models\Promotion;
use App\Pricing\Currency;
use App\Pricing\Money;
use App\Release\PublicPurchase;
use Carbon\CarbonInterface;
use Illuminate\Bus\Queueable;
use Illuminate\Mail\Mailable;
use Illuminate\Mail\Mailables\Content;
use Illuminate\Mail\Mailables\Envelope;
use Illuminate\Queue\SerializesModels;

/**
 * The concluded contract on a durable medium (45/2014. (II. 26.) Korm. rendelet, 18. §): what was ordered, the request for an early
 * start, and the full text of the exact versions accepted at checkout. In the language of the order, because those texts are too.
 *
 * A plain HTML view on purpose: the Markdown theme repeats its styles on every element, and mail programs cut long messages.
 */
class OrderConfirmation extends Mailable
{
    use Queueable, SerializesModels;

    /** @param CarbonInterface|null $activatedAt the conclusion time when the checkout itself is not marked completed yet (Stripe may send its events in any order) */
    public function __construct(public readonly CheckoutIntent $intent, public readonly ?CarbonInterface $activatedAt = null)
    {
        $this->locale(Locales::isSupported($intent->locale) ? $intent->locale : Locales::default());
    }

    public function envelope(): Envelope
    {
        return new Envelope(subject: __('emails.order_confirmation.subject'));
    }

    public function content(): Content
    {
        return new Content(view: 'mail.order_confirmation', text: 'mail.order_confirmation_text', with: [
            'rows' => $this->rows(),
            'consumer' => $this->intent->customer_type !== 'company',
            'terminationUrl' => app(PublicPurchase::class)->withdrawalFormReachable() ? route('termination.create') : null,
            'withdrawalUrl' => app(PublicPurchase::class)->withdrawalFormReachable() ? route('withdrawal.create') : null,
            'documents' => collect([$this->intent->legalDocumentVersion, $this->intent->dpaDocumentVersion])->filter()
                ->map(fn (LegalDocumentVersion $document) => [
                    'title' => $document->title.' · v'.$document->version,
                    'html' => $this->absoluteLinks(HtmlSanitizer::cleanDocument($document->body)),
                ])->values()->all(),
        ]);
    }

    /** @return array<string, string> label => value */
    private function rows(): array
    {
        $intent = $this->intent;
        $at = fn ($time): string => $time->copy()->timezone('Europe/Budapest')->format('Y-m-d H:i').' (Europe/Budapest)';
        $label = fn (string $key): string => __('emails.order_confirmation.'.$key);

        return array_filter([
            $label('order') => $intent->uuid,
            $label('ordered_at') => $at($intent->created_at),
            $label('concluded_at') => ($concludedAt = $intent->completed_at ?? $this->activatedAt) ? $at($concludedAt) : null,
            $label('buyer') => implode(', ', array_filter([trim($intent->first_name.' '.$intent->last_name), $intent->company_name, $intent->email])),
            $label('plan') => $intent->product_type->label().' '.__('pricing.plans.'.$intent->product_type->value.'.'.$intent->plan->value.'.name'),
            $label('website') => $intent->intended_website_url,
            $label('price') => $this->money((int) $intent->amount, $intent->currency).' / '.__('pricing.units.'.$intent->interval->value),
            $label('coupon') => $intent->promotion ? $this->coupon($intent->promotion) : null,
        ], filled(...));
    }

    private function coupon(Promotion $promotion): string
    {
        $value = $promotion->discount_type === 'percent' ? $promotion->percentLabel().'%' : $this->money((int) $promotion->amount_off, (string) $promotion->currency);

        return $this->intent->promotion_code.': −'.$value.', '.trans_choice('emails.order_confirmation.coupon_'.$promotion->duration, (int) $promotion->duration_months);
    }

    private function money(int $amount, string $currency): string
    {
        $currency = strtoupper($currency);

        return (new Money($amount, Currency::fromConfig($currency, (array) config('pricing.currencies.'.$currency, []), app()->getLocale())))->format();
    }

    /** Links such as /dpa work on the site only; a mail needs the full address. */
    private function absoluteLinks(string $html): string
    {
        return str_replace('href="/', 'href="'.rtrim((string) config('app.url'), '/').'/', $html);
    }
}
