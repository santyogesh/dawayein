# Dawayein architecture

## System

```mermaid
flowchart LR
  C[Customer phone<br/>QR scan] --> V[Vercel CDN] --> SSR[Server-rendered pharmacy pages<br/>backend /slug, /slug/stock ...]
  V --> P[public-web landing]
  SSR --> API
  O[Pharmacy owner] --> A[Android app<br/>Expo / React Native]
  O --> W[admin-web<br/>owner dashboard]
  S[Platform admin] --> W
  P -->|/api/v1/public/*<br/>published snapshots only| API
  A -->|Bearer JWT + X-Tenant-ID| API
  W -->|Bearer JWT + X-Tenant-ID| API
  API[FastAPI modular monolith] --> PG[(PostgreSQL)]
  API --> R[(Redis)]
  API --> S3[(S3-compatible storage)]
  WK[Celery worker + beat] --> PG
  WK --> R
  WK --> EX[Expo push]
```

- **One backend, one database, one auth model.** The Android app and the web dashboard call the same endpoints. Inventory rows carry a `version` for optimistic concurrency, so a stale edit on one device gets a `409 version_conflict` and does not silently overwrite the other device's change. Clients refetch when they regain focus.
- **Tenant = pharmacy.** Every tenant-owned table has `tenant_id`. `deps.get_tenant_context` resolves the tenant only from the caller's `user_tenant_roles`. The tenant is never taken from the request body. Lookups by ID always filter on `tenant_id` too, and return 404 instead of 403 so they don't reveal that a record exists.
- **Two inventory layers.**
  - Operational (`medicines`, `medicine_batches`, `operational_inventory`) is private and mutable.
  - Published (`stock_publications`, `published_inventory`) is an immutable snapshot. A Postgres trigger rejects `UPDATE`/`DELETE`.
  - The public API reads only the published layer.
- **Publishing.** Preview (with content hash) → owner ticks the confirmation → `POST /stock-publications` with `idempotency_key` + `expected_content_hash`.
  - A per-tenant advisory lock serialises publishes.
  - The confirmation text, owner, platform, IP and regulatory-config version are all recorded.
  - Replaying the same key returns the original publication.
  - Reminders only create `notifications` rows and never count as an update.
- **Freshness** = `never | current | due | overdue`, computed from the last publication and the versioned regulatory config. The default is a 7-day interval with a 2-day warning.
- **Regulatory config** is versioned and append-only (`regulatory_configs`). It classifies every field as `reported_mandatory | platform_required | optional | confidential`. Price transparency (PTR) applies by tenant category (`hospital`).

## ER diagram (core)

```mermaid
erDiagram
  tenants ||--|| pharmacies : has
  tenants ||--o{ tenant_domains : "custom domains"
  tenants ||--o{ user_tenant_roles : ""
  users ||--o{ user_tenant_roles : ""
  users ||--o{ auth_sessions : devices
  tenants ||--o{ pharmacy_licences : ""
  tenants ||--o{ pharmacists : ""
  tenants ||--o{ medicines : catalogue
  medicines ||--|| operational_inventory : stock
  medicines ||--o{ medicine_batches : "private batches"
  tenants ||--o{ stock_imports : ""
  stock_imports ||--o{ stock_import_errors : ""
  tenants ||--o{ stock_publications : "immutable"
  stock_publications ||--o{ published_inventory : "snapshot rows"
  stock_publications ||--o{ publication_audit_logs : ""
  tenants ||--o{ document_storage : ""
  tenants ||--o{ notifications : ""
  tenants ||--|| subscriptions : billing
  tenants ||--o{ platform_audit_logs : ""
  regulatory_configs }o--|| users : "created_by"
```

The full DDL is in `database/schema.sql`. Migrations are in `backend/alembic/versions`.

## Security

- **Login:** OTP by mobile number. The code is stored as a bcrypt hash, expires after 5 minutes, and allows 5 attempts. Login does not reveal whether a number is registered.
- **PIN:** optional, bcrypt-hashed.
- **Tokens:** short-lived JWT access tokens plus rotating refresh tokens that are stored hashed, one session per device. Users can log out of one device or all devices.
- **Rate limiting:** Redis-backed, with an in-memory fallback. Applies to the OTP, verify and PIN endpoints.
- **Uploads:** the type is checked by magic bytes, with a 5 MB cap. ClamAV scanning is optional (`DAWAYEIN_CLAMAV_HOST`).
  - Private documents are served only through expiring signed URLs.
  - Only logos and pharmacist photos are public.
  - S3 uses SSE.
- **Never public:** purchase price, supplier, batch, invoice and identity documents. A test asserts that none of these reach the public endpoints.
- **Audit trail:** `platform_audit_logs` records profile, inventory, import, verification and status changes. `publication_audit_logs` records previews, publishes, replays and blocked attempts.
- **Headers:** `nosniff`, `DENY` framing and HSTS in production. Secrets come only from environment variables. The frontends hold no secrets.

## API

There are 57 routes, and the OpenAPI spec is in `docs/api/openapi.json`. The live docs are served at `/api/docs`.

| Group | Endpoints |
|---|---|
| Auth | `POST /auth/register`, `/login`, `/verify-otp`, `/login-pin`, `/pin`, `/refresh`, `/logout`, `/logout-all`, `/push-token`; `GET /auth/me`, `/sessions`; `DELETE /auth/sessions/{id}` |
| Pharmacy | `POST /pharmacies`; `GET /pharmacies/mine`, `/me`, `/me/dashboard`, `/me/readiness`; `PATCH /me`; `PUT /me/licence`; `POST/PATCH /me/pharmacists`; `POST /me/documents`; QR `.png/.svg/-poster.pdf`; notifications + preferences |
| Inventory | `GET/POST /inventory`; `GET/PATCH/DELETE /inventory/{id}`; `GET/PUT /inventory/{id}/batches` |
| Imports | `GET /inventory/import/template.csv`; `POST /inventory/import`; `GET /inventory/imports[/{id}]`; `POST /inventory/imports/{id}/confirm|cancel` |
| Publishing | `POST /stock-publications/preview`; `POST /stock-publications`; `GET /stock-publications/history` |
| Public | `GET /public/pharmacies/{slug}`, `/public/pharmacies/{slug}/stock`, `/public/images/{id}`, `/public/regulatory-config` |
| Admin | tenants list/detail/status; verify licence/pharmacist/document/profile; metrics; compliance overview + CSV/PDF report; subscriptions; payments review; platform settings (public prices); regulatory config history/update; audit logs |

Errors always have the shape `{"error": {"code", "message", ...}}`. Lists return `{items, total, page, page_size}`.

## Assumptions and open regulatory questions

See `docs/compliance/UP-FSDA-findings.md`. In summary:

- The domain is `dawayein.in` (the brief said `medistore.in`, but the product is named Dawayein). Change it with `DAWAYEIN_PUBLIC_BASE_URL`.
- The pharmacist photo is reported as mandatory. It is shown as a warning but does not block publishing until that is confirmed.
- Whether a shared platform URL counts as the pharmacy's "own website" is unconfirmed. Custom domains are modelled in `tenant_domains` but not yet routed.
