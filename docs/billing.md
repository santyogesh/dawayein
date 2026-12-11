# Plans, payments and public prices

## Plans (yearly)

| Plan | Price | Stock updates | Website design |
|---|---|---|---|
| Base | ₹1,000 / year | Weekly (one publication per 6 days) | Classic Green template |
| Premium | ₹3,000 / year | Daily (one publication per 20 hours) | Any of 10 templates (dashboard > Website design) |

Defined in `backend/app/services/plans.py` and served at `GET /api/v1/public/plans`, so the pricing
page (`/pricing`), the dashboard (`/dashboard/billing`) and payment amounts always agree.

- A re-publish within 3 hours of the first publication of a cycle counts as a correction and is always allowed.
- Trial, expired and unpaid pharmacies get Base features. Billing never hides a public page or stops the
  weekly FSDA update; a lapsed Premium just loses daily updates and goes back to the Classic Green template (its pick is kept for when it renews).
- Paying for the same plan before it ends adds a year to the current end date. Switching plan starts a new year from the payment date.

## Payments

`backend/app/services/payments.py` has a small provider interface. Today the only provider is
`manual`: the owner pays by UPI or bank transfer, enters the UTR, and a platform admin confirms it
under **Payments** in the dashboard. Set `DAWAYEIN_MANUAL_UPI_ID` (and optionally
`DAWAYEIN_MANUAL_BANK_DETAILS`) so owners see where to pay.

To add a gateway (Razorpay, Cashfree, PhonePe, ...): subclass `PaymentProvider`, implement
`start_checkout` and `parse_webhook` (verify the signature there), register it in `PROVIDERS`, set
`DAWAYEIN_PAYMENT_PROVIDER`, and point the gateway webhook at `POST /api/v1/billing/webhook/<code>`.
Admin confirmation and webhooks both finish through `mark_paid`, which activates the year.

## Medicine prices on public pages

Off by default. This is the `public_prices_enabled` flag in the regulatory config. Super admins can flip it
under **Platform settings**, which saves a new regulatory config version. Switching it off hides prices at
once, including in older publications. Switching it on shows prices from each pharmacy's next stock
publication. It covers MRP for all pharmacies and PTR/PTC for hospital pharmacies.

The public pricing page is the React app at `/pricing` (vercel.json routes it to public-web; every other
`/<slug>` path is a server-rendered pharmacy page). Website templates (`backend/app/site_templates.py`) are applied to those server-rendered pages; `/<slug>?preview=<template>` shows any template for the dashboard picker.
