# UP FSDA pharmacy website requirement: research notes

> **Status: reported requirements. The order text has not been seen.** No copy of the circular is published online
> (fsda.up.gov.in has nothing indexed). Everything below comes from news reports, district notices quoted in the press,
> and pharmacies' own disclosure pages.
> Dawayein does **not** make a pharmacy legally compliant. Each owner should get a copy of the order from their district
> Drug Inspector / Assistant Commissioner (Drugs) and confirm the details.
> Last researched: 11 Dec 2026.

Confidence labels used here and in `backend/app/regulatory.py`:

- **order_reported**: several independent reports agree (e.g. ETV Bharat, The Statesman, Amar Ujala district reports).
- **single_source**: one report, a vendor guide, or one pharmacy's own disclosure page.

## The order

| Item | Detail | Confidence |
|---|---|---|
| Issued by | Commissioner, Food Safety and Drug Administration, UP (Dr. Roshan Jacob) | order_reported |
| Date | **1 Oct 2026**; operators notified from 6 Oct 2026 | order_reported (Statesman, Amar Ujala) |
| Reference | **FSDA/OC/2026-27/3208** (trade press, Vyapar; one pharmacy page dates it 06.10.2026 and also cites **FSDA/26-27/838 dated 01.10.2026**) | single_source |
| In force | **1 Nov 2026** | order_reported |
| Legal basis | Issued under the **Drugs (Prices Control) Order, 2013**; information demanded under the **Drugs and Cosmetics Act, 1940** | order_reported (Statesman) |
| Purpose | Self-disclosure / price transparency. Officials say it is *not* a price control or margin cap | order_reported |
| Applies to | All retail pharmacies in UP; extra price duties for pharmacies **in hospital premises or serving in-patients** | order_reported |

## What every pharmacy must show (public website, no login)

| Requirement | Confidence | Dawayein |
|---|---|---|
| Pharmacy name, **drug licence number**, **licence holder name** | order_reported | `/{slug}`, blocks publishing if missing |
| **Address of the licensed premises** (licence holder address) | order_reported | `/{slug}` |
| Appointed pharmacist's **name, registration number, photograph** | order_reported | `/{slug}`, supports several pharmacists |
| **Stock information, updated weekly** | order_reported | `/{slug}/stock`, `/{slug}/updates`, freshness banner, reminders |
| Licence form (20/21), validity, issuing authority | single_source (UdyogBill; VRS Pharmacy page) | shown; warning only |
| Pharmacist qualification, council, registration validity | single_source | shown; warning only |
| Website address shown **prominently at the counter** | order_reported | `/{slug}/counter` printable poster, PDF poster in dashboard |
| Access through a **QR code or app** | order_reported | permanent QR (`/{slug}/qr.png`, `.svg`) |
| Manufacturers' **price list displayed** where anyone can see it (DPCO 2013) | order_reported (Statesman) | manual checklist item |
| QR code **on bills** | single_source (Bharat Samachar) | manual checklist item; SVG offered for bill templates |

## Extra for hospital pharmacies

Pharmacies inside hospital premises, or serving in-patients, must also publish for **medicines and medical devices**:
manufacturer, brand name, generic name, **PTR** (price to retailer, i.e. their purchase rate) and **PTC** (price to consumer).
(order_reported: ETV Bharat, The Statesman, UP Ki Baat, Amar Ujala.) Some district notices also mention MRP.

Dawayein: `price_transparency` in the config. **Public prices are switched off platform-wide for now**
(`public_prices_enabled: false`, owner decision Dec 2026). While off, the checklist marks PTR/PTC as *missing* for
hospital pharmacies and their page tells patients to ask at the counter.

## Enforcement seen so far

- Special inspection drive of all hospital pharmacies until 4 Dec 2026; inspectors report daily (The Statesman).
- Notices give **3 days** (Sonbhadra) to **7 days** (Amroha) to comply or to produce purchase invoices, sale bills and
  stock reconciliation. Threatened action: ban on sales, licence suspension/cancellation.
- Nine Lucknow hospital pharmacy licences suspended; 34 notices in Amroha for missing QR codes.

## Still open

1. "Stock information": availability only, or quantity, batch and expiry? Reports don't say. Dawayein shows
   availability (available / low / out of stock) and never quantity or batch.
2. Whether a shared platform URL (`dawayein.in/<slug>`) counts as the pharmacy's "own website". Each pharmacy gets real,
   crawlable, server-rendered pages; custom domains are modelled (`tenant_domains`) but not yet routed.
3. Exact meaning of "serving in-patients" for stand-alone shops near hospitals.
4. Retention of past stock lists. Dawayein keeps every published list, unchanged, and shows them at `/{slug}/updates`.

## How the rules map to the product

- `backend/app/regulatory.py`: versioned config, every field classified `reported_mandatory` (blocks publishing),
  `reported_unconfirmed` (warns), `platform_required`, `optional` or `confidential` (never public). `rules` lists the
  checklist with its confidence.
- `GET /api/v1/pharmacies/me/compliance` and `GET /api/v1/admin/tenants/{id}/compliance`: per-pharmacy checklist
  (met / missing / warning / manual / not applicable).
- Server-rendered public pages in `backend/app/routers/site.py` and `backend/app/templates/site/`.

## Sources

- ETV Bharat (Hindi), 6 Oct 2026: <https://www.etvbharat.com/hi/state/all-retail-pharmacies-in-up-required-to-create-website-provide-pharmacy-information-to-patients-ups26100600423>
- ETV Bharat (English), 30 Oct 2026: <https://www.etvbharat.com/en/state/uttar-pradesh-mandates-hospital-pharmacies-to-display-rate-list-chemists-raise-concerns-enn26103004117>
- The Statesman, special drive: <https://www.thestatesman.com/cities/lucknow/up-fsda-launches-special-drive-for-patients-benefit-all-hospital-pharmacies-in-the-state-to-be-inspected-1503666501.html>
- Amar Ujala, Amroha (2 Dec 2026): <https://www.amarujala.com/uttar-pradesh/amroha/notices-issued-to-34-private-hospitals-for-failing-to-display-qr-codes-at-their-pharmacies-jpnagar-news-c-284-1-jpn1023-179118-2026-12-02>
- Amar Ujala, Sonbhadra (7 Dec 2026): <https://www.amarujala.com/uttar-pradesh/sonebhadra/hospital-medical-stores-will-be-required-to-create-a-website-and-display-a-price-list-of-medicines-sonbhadra-news-c-194-1-son1033-157428-2026-12-07>
- UP Ki Baat: <https://www.upkibaat.com/up-hospital-pharmacy-medicine-price-transparency-rule/>
- Bharat Samachar: <https://bharatsamachartv.in/now-it-will-be-difficult-to-hide-the-purchase-and-sale-price-of-medicines-in-hospitals-and-medical-stores-qr-code-will-reveal-every-secret/>
- Vyapar summary: <https://vyaparapp.in/blog/up-fsda-pharmacy-website-rule/>
- VRS Pharmacy disclosure page (example of a live page): <https://vrspharmacy.in/mandatory-disclosure-upfsda-2/>
- UdyogBill guide (vendor, treat with care): <https://udyogbill.com/blog/up-fsda-hospital-pharmacy-website-qr-standee-compliance-guide>
- Pharmabiz, 13 Oct 2026 (UPCDA reaction; could not be fetched this time)
