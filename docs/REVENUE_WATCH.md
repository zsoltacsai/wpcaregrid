# Revenue watch

Owner Admin > Billing > Revenue watch is a read-only annual view of paid, live subscription invoices. It groups by the immutable billing identity attached to the invoice, billing country, buyer type and original currency. Invoices without a country or supported buyer type appear under `unknown`.

The revenue total uses the amount paid less the Stripe tax amount, in the invoice currency. Refund markers carry Stripe's cumulative refunded amount and are subtracted when linked to the invoice in that currency. An invoice with a refund marker is counted in the refund column. Unlinked refunds are listed as a count and require manual matching in Stripe and with the accountant; no allocation is guessed, so those amounts still need to be subtracted from gross totals. Test-mode `invoice.paid` events are excluded.

The Hungarian AAM indicator uses configured yearly limits only (20,000,000 HUF in 2026, 22,000,000 in 2027, 24,000,000 in 2028). It includes Hungarian buyers and EU private individuals in other member states while their sales remain under the common EU threshold. EU companies and buyers outside the EU do not count. The EU private-individual indicator sums the current and previous calendar year against the single 3,100,000 HUF limit.

The application has no exchange-rate source and does no conversion. Foreign currencies remain visible in their own units and make affected indicators incomplete; the accountant's HUF figure is needed. There is no manual HUF entry because the existing settings pattern does not provide a suitably auditable per-year/per-group record. The page signals only: it never changes prices, tax treatment, registration, sales, invoices or sends email. It shows no customer names or contact data.

On production, `/owner/billing/revenue-watch` is closed unless `billing_read` is included in `PRODUCTION_OWNER_SURFACES`. System shows an attention item when either configured indicator reaches 80%.
