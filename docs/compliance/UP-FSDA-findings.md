# UP FSDA pharmacy website requirement: research notes

> **Status: reported requirements, not verified against the original order.**
> Dawayein does **not** make a pharmacy legally compliant. Each owner should get a copy of the circular
> from their district Drug Inspector / Assistant Commissioner (Drugs) and confirm the details.
> Researched: 11 Dec 2026.

## What has been reported

| Item | Reported detail | Confidence |
|---|---|---|
| Issuing authority | Commissioner, Food Safety & Drug Administration (FSDA), Uttar Pradesh | Several news outlets agree |
| Reference | Circular **FSDA/OC/2026-27/3208** (reported as dated 1 Oct 2026; district follow-ups from 6 Oct) | Taken from trade press (Pharmabiz, Vyapar). Original order not seen |
| Effective | **1 November 2026** | Several outlets agree. Later reports mention inspections in Nov 2026 |
| Applies to | All retail chemists/medical stores in UP, **including hospital pharmacies** | Several outlets agree |
| Website | Must be public and open to everyone, with no login | Several outlets agree |
| Licence | Pharmacy name, **drug licence number**, **licence holder name and address** | Several outlets agree |
| Premises | **Address of the licensed premises** | Several outlets agree |
| Pharmacist | Appointed/registered pharmacist's **name, registration number and photograph** | Several outlets agree. One source also mentions qualification (D.Pharm/B.Pharm) and the UP State Pharmacy Council. Treat these as *unconfirmed* |
| Stock | Medicine stock information, **updated weekly** | Several outlets agree. **How much detail is required (batch, quantity, price) is not specified** |
| Counter display | Website URL shown **prominently at the billing counter**, plus a **QR code** (some reports also mention an app) | Several outlets agree. Unclear whether an app is an alternative or an addition |
| Price disclosure | **PTR (price to retailer) and PTC/MRP (price to consumer)**, with manufacturer, brand and generic name, for **hospital pharmacies / pharmacies serving in-patients** | Reported. The scope of "serving in-patients" is not defined |

## Open questions (flagged, not guessed)

1. What counts as "stock information"? Availability only, or quantity, batch and expiry too? → configurable (`public_inventory_fields`).
2. When exactly does a weekly update fall due: a rolling 7 days, or a fixed weekday? → configurable (`stock_update_interval_days`, `due_warning_days`).
3. Whether PTR/PTC applies to standalone retail stores. → configurable per tenant category (`price_transparency.applies_to`).
4. Whether the pharmacist's qualification and council name are required. → modelled, marked `platform_required` until confirmed.
5. Whether a shared platform URL (`dawayein.in/<slug>`) counts as the pharmacy's "own website". → not confirmed. Custom domains are supported via `tenant_domains`.
6. Whether any record must be retained, and for how long. → publication snapshots are immutable and kept indefinitely.

## How this maps to Dawayein

These are the seeded defaults in regulatory config v1 (`backend/app/regulatory.py`). Each field is classified as:

- `reported_mandatory`: listed in several reports. Shown publicly, and publishing is blocked if it is missing.
- `platform_required`: needed by the platform.
- `optional`: optional business information.
- `confidential`: never public (purchase price, supplier, batch purchase info, Aadhaar, identity documents).

The UI always uses the word **"reported"** and never "legally required". The footer of every public page says
the listing does not certify compliance.

## Sources

- Pharmabiz, 13 Oct 2026: "UP FSDA's mandate for websites puts retailers in quandary"
- Vyapar blog: "UP FSDA Pharmacy Website Rule 2026"
- GKToday: "Uttar Pradesh Orders Online Disclosure by Pharmacies"
- MocDoc, Mediflux, Aushadhi Darpan, UdyogBill (secondary summaries)
