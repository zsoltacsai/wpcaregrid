# Billing reconciliation markers (refunds and disputes)

Visibility only. When Stripe reports a refund or a dispute, WP CareGrid records a typed marker for the Owner to review. The marker **never** cancels a subscription, changes access or entitlements, issues or cancels an invoice, sends a customer e-mail or starts any job. What a refund or a lost dispute means commercially is a human decision made in Stripe and with the accountant.

## Events

The webhook endpoint subscribes to twelve events: the nine of [STRIPE_TEST_MODE.md](STRIPE_TEST_MODE.md) plus

| Event | Marker |
| --- | --- |
| `charge.refunded` | `kind = refund`, one per charge. `amount` is Stripe's cumulative `amount_refunded`; `charge_amount` the original charge. Full vs partial is derived from those two integers (`full` only when the refund covers the charge; `unknown` when either is missing). |
| `charge.dispute.created` | `kind = dispute`, one per dispute. `external_status` is Stripe's dispute status as reported (`needs_response`, `under_review`, `warning_*` ...). |
| `charge.dispute.closed` | The same marker; `external_status` becomes `won`, `lost`, `warning_closed` or `prevented`. This is a **status**, not a money movement; the stored amount stays the disputed amount. |

`charge.dispute.funds_withdrawn` / `.funds_reinstated` are not subscribed: the dispute status already tells the Owner what to do, and the money itself is in Stripe. `invoice.finalized` is handled by the code (billing snapshot) but was never part of the documented list; subscribing to it is optional and unchanged by this work.

Signature, five-minute tolerance, `livemode` and mode checks (`AcceptStripeWebhook`) apply unchanged; the events go through the same signed inbox and the same `stripe_events` deduplication, in the same transaction as the marker.

## Data (`billing_reconciliation_markers`)

One row per refunded charge or dispute, unique on `(kind, stripe_object_id)`; the creating event ID (`stripe_event_id`) is unique as well, so a replay or a concurrent delivery can never create a second row. Stripe identifiers, integer minor-unit amounts, a 3-letter currency, Stripe's dispute status and reason code, and the Owner workflow (`status`: `open` -> `acknowledged` -> `resolved`, with who and when). No customer names, e-mail addresses or card data are copied; customer details are shown through the link to the existing customer.

Links (`customer_id`, `subscription_id`, `billing_invoice_id`) are set only when Stripe's identifiers resolve unambiguously and agree: the payment intent matches exactly one stored `billing_invoices` row, and the Stripe customer (when sent) maps to the same customer. Anything else (no payment intent, an invoice not stored yet, two candidates, a conflict) leaves the marker **unlinked**; nothing is guessed. An unlinked marker fills its links later from a further event for the same object or from the lookup below; links are never replaced. The payment of a one-off recovery offer has no invoice; the marker is then linked to the offer's customer only.

**Finding the invoice.** The pinned Stripe API no longer names the payment intent on the invoice, so on live events the webhook usually finds no invoice. `stripe:markers:link` (every 15 minutes, `App\Billing\LinkReconciliationMarkers`) asks Stripe which invoice the payment intent paid (`GET /v1/invoice_payments`, read-only) and fills the links when the invoice is stored here, has a customer and does not contradict the marker's customer. A conflict the webhook saw is only logged, not stored, so the lookup may still link such a marker to the customer of the payment itself. It also stores the payment intent on the invoice and puts the invoice intent of a refund under review. The marker is recorded by the webhook at once and never waits for this. It retries for 7 days; two invoices, an invoice not stored here or a conflicting customer leave the marker as it is, and the Owner matches it by the payment intent in Stripe. Needs the live check with the first real purchase and refund.

## Delivery order

- Refund amounts only grow (Stripe's figure is cumulative): the larger amount wins whatever the delivery order, so a late partial-refund event cannot lower a full refund.
- A closed dispute is never reopened by a late `created` event. `closed` arriving first creates the marker with the final status.
- Otherwise an older event (by Stripe's `created`) does not overwrite newer state; the marker records the newest event applied.
- An unrecognised dispute status is logged (identifier and a sanitised status string, nothing else) and stored as `unknown`; it is not mapped to a known status.
- If the amount or status changes after the Owner acknowledged or resolved a marker, it returns to `open` and the change is audited (`billing_marker.updated`, `reopened`).

## Owner Admin (English only)

- Dashboard: **Open refunds and disputes** count.
- Billing area: `Owner > Invoice intents` links to **Refunds and disputes** (`/owner/billing/markers`, filter open / acknowledged / resolved / all, 25 per page).
- Customer page: a **Refunds and disputes (Stripe)** section when the customer has linked markers.
- Acknowledge / Mark resolved: POST, CSRF, `throttle:owner-sensitive`, ability `owner.billing.invoices.view`. Audit events `billing_marker.recorded` (system), `billing_marker.updated` (system), `billing_marker.linked` (system), `billing_marker.acknowledged`, `billing_marker.resolved` (owner), subject `billing_marker:{uuid}`.
- The monitoring engine and its in-app alerts work on websites and incidents, so counting these markers there is not a small reuse and was not done; the dashboard count and the list are the surface.

## Customers

Markers are never shown in the customer portal or in any customer e-mail, and no customer route reads the table. Tests cover the portal, cross-tenant customer pages and owner-route access with a customer or operator login.

## Production gate

On the `production_owner` profile nothing is open until named: the marker list is the surface `billing_read` in `PRODUCTION_OWNER_SURFACES` (with the invoice intents), and acknowledge/resolve are the write name `billing_markers_manage` in `PRODUCTION_OWNER_MUTATIONS` (exact POST paths, no other method). The release that added those names changed no default. The dashboard count and, with `customers_read`, the customer-page section are reads on already-open pages. See [PRODUCTION_OPERATOR_CONSOLE.md](PRODUCTION_OPERATOR_CONSOLE.md), "Owner Admin write names".

## Not covered

- No automatic customer or accounting action, no correction invoice (the invoice-intent follow-up for a refund only asks for a human review).
- Marker rows are not yet part of the privacy retention scanner or export inventory (they hold Stripe identifiers and amounts only, customer FKs are `nullOnDelete`).
- Disputes are not matched to charges beyond the payment intent.
- A refund that later fails lowers Stripe's `amount_refunded`, but the marker keeps the earlier, higher amount (it only grows) and may still say "Fully refunded"; `charge.refund.updated` is not subscribed. Check the charge in Stripe before acting on a marker.
