<?php

return [

    'greeting' => 'Hello :name,',
    'signature' => 'WP CareGrid',
    'support' => 'Questions? Reply to this email.',
    'password_reset' => [
        'subject' => 'Password reset request',
        'greeting' => 'Hello,',
        'intro' => 'We received a password reset request for your account.',
        'action' => 'Reset password',
        'expiry' => 'This link will expire in :count minutes.',
        'ignore' => 'If you did not request a password reset, no further action is needed.',
    ],

    'activation' => [
        'subject' => 'Activate your WP CareGrid account',
        'intro' => 'Thank you for your order. Your payment has been confirmed.',
        'body' => 'Set a password to activate your account. From your account you can follow your subscription and connect your website.',
        'action' => 'Set your password',
        'expiry' => 'This link is valid for 7 days. If it has expired, use "Forgot password" on the login page with this email address.',
        'ignore' => 'If you did not place this order, you can ignore this email.',
    ],

    'staff_invitation' => [
        'subject' => 'Your WP CareGrid login',
        'intro' => 'You have been given access to the WP CareGrid :area.',
        'body' => 'Set a password to activate your login. Nobody else knows or sets it.',
        'action' => 'Set your password',
        'expiry' => 'This link can be used once and is valid for :hours hours.',
        'ignore' => 'If you did not expect this email, you can ignore it.',
        'areas' => [
            'operator' => 'operator console',
            'owner' => 'owner administration',
        ],
    ],

    'welcome' => [
        'subject' => 'Welcome to WP CareGrid',
        'intro' => 'Your account is active.',
        'body' => 'The next step is to add your website so we can start the initial check.',
        'action' => 'Go to your account',
    ],

    'payment_confirmation' => [
        'subject' => 'Payment received',
        'intro' => 'We have received your payment of :amount for :plan.',
        'body' => 'An invoice will follow separately.',
        'action' => 'View subscription',
    ],

    'payment_failed' => [
        'subject' => 'Your payment did not go through',
        'intro' => 'A payment of :amount for :plan could not be collected.',
        'body' => 'Stripe will retry the payment. Please check that your payment method is valid to avoid an interruption of the service.',
        'action' => 'View subscription',
    ],

    'backup_exhausted' => [
        'subject' => 'Scheduled backup did not complete',
        'intro' => '{1} The scheduled backup of :host did not complete after :attempts attempt.|[2,*] The scheduled backup of :host did not complete after :attempts attempts.',
        'period' => 'Backup period: :period (UTC).',
        'body' => 'No verified backup exists for this period. A new attempt is made in the next backup period. Your backups and their status are listed in your account.',
        'action' => 'View backups',
    ],

    'backup_exhausted_owner' => [
        'subject' => 'Scheduled backup retries used up',
        'intro' => '{1} The scheduled backup of :host used up its :attempts attempt without a verified backup.|[2,*] The scheduled backup of :host used up its :attempts attempts without a verified backup.',
        'detail' => 'Website :uuid, period :period (UTC).',
        'action' => 'Open website',
    ],

    'eu_sales_list_due' => [
        'subject' => 'EU sales list for the A60 report: :month',
        'intro' => 'The list of reverse-charge invoices for :month has :count invoice(s). The A60 report and the VAT return are due by the 20th of this month. Please send the list to the accountant.',
        'missing' => 'Payments from the EU without a recorded invoice: :count. They may be missing from the list.',
        'action' => 'Open the list',
    ],
    'owner_payment_received' => [
        'subject' => 'Payment received: issue the invoice',
        'intro' => 'Stripe confirmed a payment of :amount for :plan.',
        'invoice' => 'Invoices are issued by hand for now. Please issue the invoice for this payment in Vendolum.',
        'detail' => 'Stripe invoice: :invoice.',
        'decision' => 'Do not issue the invoice yet. A decision is needed first:',
        'checking' => 'Do not issue the invoice yet. The VAT number is being checked again; the page shows the result.',
        'text_other' => 'Text on the invoice: as the accountant said.',
        'text' => 'Text on the invoice: :text. VAT code: :code.',
        'action_invoice' => 'Open invoice data',
        'action' => 'Open customer',
    ],

    'termination_receipt' => [
        'subject' => 'We received your cancellation',
        'intro' => 'We confirm that we have received the cancellation of your contract.',
        'next' => 'If the exact end day is not shown above, we send it in a separate email. No further fee is due for the time after the contract ends. If you did not send this cancellation, please reply to this email.',
    ],

    'termination_received_owner' => [
        'matched' => 'The address belongs to a customer.',
        'not_matched' => 'The address belongs to no customer.',
        'subject' => 'Contract cancellation received: act before the next charge',
        'intro' => 'Somebody cancelled a contract through the public form. The cancellation counts from the time of receipt. Set the subscription to end on the day below before Stripe charges the next period.',
        'next' => 'The sender is not verified: compare the details with the order first, and ask at the customer\'s known address if in doubt. If no exact day is shown, find the contract and write the day to the address in the customer\'s record, never to another address typed in the form. Nothing has been cancelled or refunded automatically.',
    ],

    'withdrawal_receipt' => [
        'subject' => 'We received your withdrawal statement',
        'intro' => 'We confirm that we have received your statement of withdrawal from the contract.',
        'next' => 'We review it and reply by email. If you did not send this statement, please reply to this email.',
    ],

    'withdrawal_received_owner' => [
        'subject' => 'Withdrawal statement received: act within 14 days',
        'intro' => 'A consumer sent a withdrawal statement through the website. Check the order, cancel the subscription and refund the amount due within 14 days of receipt.',
        'next' => 'The sender is not verified: compare the details with the order before you refund. Nothing has been cancelled or refunded automatically.',
    ],

    'order_confirmation' => [
        'subject' => 'Confirmation of your order',
        'intro' => 'We have received your order, and the contract is concluded. Please keep this email.',
        'order' => 'Order ID', 'ordered_at' => 'Ordered at', 'concluded_at' => 'Contract concluded at', 'buyer' => 'Customer',
        'plan' => 'Plan', 'website' => 'Website', 'price' => 'Fee', 'coupon' => 'Coupon',
        'coupon_once' => 'for the first billing period', 'coupon_forever' => 'for every billing period', 'coupon_repeating' => '{1} for :count month|[2,*] for :count months',
        'renewal' => 'The subscription renews automatically until you cancel. You can cancel at any time in your account.',
        'cancel_online' => 'You can also cancel without signing in:',
        'early_start' => 'Your request for an early start',
        'withdrawal' => 'Withdrawal and termination',
        'withdrawal_text' => 'If you ordered as a private person, you may withdraw from or terminate the contract without giving a reason within 14 days of its conclusion. The terms below contain the details.',
        'withdrawal_online' => 'You can do it online here:',
        'withdrawal_reply' => 'To do so, simply reply to this email.',
        'documents' => 'The full text of the documents you accepted is below.',
    ],

    'subscription_activated' => [
        'subject' => 'Your subscription is active',
        'intro' => 'Your :plan subscription is active.',
        'body' => 'Add your website in your account to start onboarding.',
        'action' => 'Add your website',
    ],

    'subscription_canceled' => [
        'subject' => 'Your subscription has been canceled',
        'intro' => 'Your :plan subscription has been canceled.',
        'body' => 'Maintenance for the website on this plan has stopped. If this was not intended, reply to this email.',
        'action' => 'View subscription',
    ],

    'lifecycle' => [
        'action' => 'View billing',
        'cancellation_scheduled' => ['subject' => 'Subscription cancellation scheduled', 'body' => 'Your :plan subscription will remain active until the end of the paid period, then it will end.'],
        'subscription_reactivated' => ['subject' => 'Subscription reactivated', 'body' => 'Your request to keep the :plan subscription active was confirmed.'],
        'upgrade_completed' => ['subject' => 'Plan change confirmed', 'body' => 'Your :plan plan change was confirmed after payment.'],
        'upgrade_payment_failed' => ['subject' => 'Plan change not applied', 'body' => 'The payment for your plan change could not be collected, so the change was not applied. Your current :plan plan remains active. You can request the change again from your account.'],
        'downgrade_scheduled' => ['subject' => 'Plan change scheduled', 'body' => 'Your :plan (:interval) plan change is scheduled for the next renewal. Your current access remains until then.'],
        'payment_recovered' => ['subject' => 'Payment issue resolved', 'body' => 'Payment for your :plan subscription was confirmed and service access is active.'],
        'grace_started' => ['subject' => 'Action needed for your subscription payment', 'body' => 'We could not collect payment for :plan. Your account remains available during the payment grace period.'],
        'grace_reminder' => ['subject' => 'Reminder: subscription payment needs attention', 'body' => 'Please update the payment method for :plan before the grace period ends.'],
        'invoice_available' => ['subject' => 'Your invoice is available', 'body' => 'A billing document for :plan is available in your account.'],
        'billing_action_required' => ['subject' => 'Billing action required', 'body' => 'Please review the billing details for :plan in your account.'],
    ],
    'billing_intervals' => ['monthly' => 'monthly', 'annual' => 'annual'],
];
