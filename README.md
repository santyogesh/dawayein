# Dawayein (दवाएँ)

Multi-tenant SaaS for retail medical stores in Uttar Pradesh. Every pharmacy gets:

- a server-rendered public website (`dawayein.in/<slug>` and `/<slug>/stock`) showing its drug licence, registered pharmacist, premises and its **current medicine stock list**, in one of 10 website templates (Premium; Base uses the default). Medicine prices are hidden by default (`public_prices_enabled` in the regulatory config)
- a permanent counter QR code
- an Android app and web dashboard to manage it all

> ⚠️ **Not legal advice and not a compliance guarantee.** The UP FSDA requirements built into this platform are taken from *news reports
> and district notices* about the order of 1 Oct 2026 (circular FSDA/OC/2026-27/3208, in force 1 Nov 2026). The order text itself has not been seen. See [docs/compliance/UP-FSDA-findings.md](docs/compliance/UP-FSDA-findings.md).
> All regulatory rules are configurable (`/admin/regulatory`), so they can be corrected once the circular is verified.

| Folder | What |
|---|---|
| `backend/` | FastAPI · SQLAlchemy 2 · Alembic · Postgres · Redis/Celery. 26 integration tests |
| `public-web/` | Public pharmacy SPA (React · Vite · TS · Tailwind · TanStack Query) |
| `admin-web/` | Owner dashboard + platform super-admin |
| `android/` | Owner app (Expo / React Native), with APK and Play build scripts |
| `database/` | `schema.sql` (generated from migrations) |
| `infrastructure/` | Deployment guide, backup script |
| `docs/` | Architecture, ER diagram, API (OpenAPI), compliance research |
| `scripts/` | `export-demo-data.sh` |

## Quick start (local)

```bash
docker compose up -d db redis
cd backend && pip install -r requirements-dev.txt
alembic upgrade head
python -m app.seed_demo --publish      # demo tenant "Sant Medical" + platform admin
uvicorn app.main:app --reload          # http://localhost:8000/api/docs
pytest -q                              # needs DB "dawayein_test"

cd ../public-web && npm i && npm run dev   # http://localhost:5173/sant-medical
cd ../admin-web  && npm i && npm run dev   # http://localhost:5174/dashboard/  (password login; see DEPLOY.md for admin env vars)
cd ../android    && npm i && npx expo start
```

Or run everything with `docker compose up --build` (API + worker + Postgres + Redis).

## Demo tenant

| | |
|---|---|
| Pharmacy | **Sant Medical**, Atrauli, Aligarh, Uttar Pradesh 202280 |
| Licence holder | Yogesh Sant |
| Licence no. | `DEMO-UP-ALG-20B/21B-xxxxx` (randomly generated, **not a real licence**) |
| Pharmacist | "Demo Pharmacist", `UPPC-DEMO-00000` (placeholder, replace with the real pharmacist) |
| Phone | 9000000001 (placeholder) |
| Stock | 40 common medicines with indicative MRPs. Some are low or out of stock |
| Owner login | 9000000001 + `DAWAYEIN_DEMO_OWNER_PASSWORD` · Admin: `DAWAYEIN_ADMIN_MOBILE` / `DAWAYEIN_ADMIN_PASSWORD` |

The demo page shows a "DEMO PAGE" banner. Before going live, replace the licence number, pharmacist details, photo and phone with the real ones. Then turn off `is_demo` in the `pharmacies` table.

`npm run build:demo` in `public-web/` builds a single self-contained HTML file of the public page from the exported snapshot (`scripts/export-demo-data.sh`).

## Key design rules

- Operational inventory and published inventory are separate tables. The public API reads only immutable snapshots, and a DB trigger blocks any edits to them.
- Publishing needs the owner's explicit confirmation. It is idempotent, audited, and rejected if the stock changed after the preview.
- A reminder never counts as an update. The public page shows *current / due / overdue / never* and never presents stale stock as fresh.
- Tenant isolation is enforced in the backend for every query, and the tests cover it.

More detail is in [docs/architecture.md](docs/architecture.md), [docs/billing.md](docs/billing.md) (plans, payments, public prices) and [infrastructure/DEPLOY.md](infrastructure/DEPLOY.md).
