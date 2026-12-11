# Deployment

Each piece deploys independently: the backend container, two static frontends, and the Android app.

## 1. Backend (AWS example, replaceable)

| Need | AWS | Alternative |
|---|---|---|
| Container | ECS Fargate / App Runner | Fly.io, Render, any Docker host |
| Postgres 16 | RDS (Multi-AZ, PITR on, encrypted) | Neon, Supabase, Cloud SQL |
| Redis | ElastiCache | Upstash |
| Files | S3 (SSE, block public access) | Cloudflare R2, MinIO |
| Secrets | Secrets Manager → env vars | Doppler, Vault |

Steps:

1. Build and push the image. CI pushes `ghcr.io/<owner>/dawayein/api:<sha>` on `main`.
2. Run two services from the same image:
   - **api:** the default command. It runs `alembic upgrade head`, then uvicorn.
   - **worker:** `celery -A app.worker worker -B --loglevel=info`. Run exactly one beat instance.
3. Set these environment variables (see `backend/.env.example`):
   - `DAWAYEIN_ENV=production`
   - a random `DAWAYEIN_JWT_SECRET`
   - `DAWAYEIN_DATABASE_URL`
   - `DAWAYEIN_REDIS_URL`
   - `DAWAYEIN_STORAGE_BACKEND=s3`
   - `DAWAYEIN_S3_BUCKET`
   - `DAWAYEIN_PUBLIC_BASE_URL=https://dawayein.in`
   - `DAWAYEIN_CORS_ORIGINS=https://dawayein.in,https://app.dawayein.in`
4. Connect a real SMS provider in `app/services/common.py::send_sms`, for example MSG91 with a DLT-registered template. In production the OTP is never echoed back by the API.
5. Put it behind an HTTPS load balancer at `api.dawayein.in`. Point the health check at `/healthz`.
6. Seed the platform admin once: `python -m app.seed_demo`. This creates admin mobile `9000000000` and the demo tenant. Change the admin's number in the DB afterwards.

## 2. Backups

- Turn on RDS automated snapshots and PITR (14 days).
- Also run `infrastructure/backup-postgres.sh` nightly to a separate bucket or account.
- Rehearse a restore every month.

## 3. Option B: everything on Vercel (one project, root `vercel.json`)

One Vercel project and one domain, using Vercel Services:

| Path | Service | Notes |
|---|---|---|
| `/api/*` | `backend` (FastAPI, `backend/app/main.py`) | API, `/api/docs`, `/api/healthz`, cron endpoints |
| `/dashboard/*` | `admin-web` (Vite, built with base `/dashboard/`) | owner + super-admin dashboard |
| `/` and `/assets/*` | `public-web` (Vite) | landing page |
| everything else | `backend` | server-rendered pharmacy pages: `/<slug>`, `/<slug>/stock`, `/<slug>/stock.csv`, `/<slug>/updates`, `/<slug>/counter`, `/<slug>/qr.png`, plus `/robots.txt` and `/sitemap.xml` |

No service bindings are needed: both frontends call the API from the browser on the same origin (`/api/...`).

Required project environment variables:

- `DAWAYEIN_ENV=production`, `DAWAYEIN_JWT_SECRET`
- `DAWAYEIN_DATABASE_URL`: use a *pooled* Postgres URL (Neon or Supabase pooler, or RDS Proxy), because each function instance opens its own connections.
- `DAWAYEIN_STORAGE_BACKEND=s3`, `DAWAYEIN_S3_BUCKET`, `DAWAYEIN_S3_ENDPOINT_URL` (R2/MinIO) plus `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY`. The function filesystem is read-only, so local storage is refused in production on Vercel.
- `DAWAYEIN_PUBLIC_BASE_URL=https://dawayein.in` (the address the QR codes encode)
- `DAWAYEIN_REDIS_URL` (optional; used for rate limiting. Without it, limits are per instance only.)
- `CRON_SECRET`: Vercel Cron sends it as a Bearer token to `/api/v1/internal/cron/*`.
- `DAWAYEIN_ADMIN_MOBILE` + `DAWAYEIN_ADMIN_PASSWORD` (10+ chars): logging in with these creates or promotes the platform admin. No SMS or seeding needed.
- `DAWAYEIN_AUTH_METHODS`: `password` (default; no SMS needed) or `password,otp` once an SMS provider is connected. With password-only signup, mobile numbers are not verified.
- Optional `DAWAYEIN_SEED_DEMO=1` + `DAWAYEIN_DEMO_OWNER_PASSWORD`: creates the Sant Medical demo during the build.

Migrations run automatically during the backend build (`python -m app.vercel_build`). They are skipped when no database URL is set for that environment.

Check setup at `/api/healthz/ready`. It reports config problems, database connection, migration state and whether an admin exists, without showing secrets.

Differences from the Docker setup:

- **No Celery.** One Vercel Cron job (`/api/v1/internal/cron/daily`) runs once a day around 09:00 IST. The Hobby plan allows each cron at most once a day and may fire it any time within that hour. It sends reminders, checks document expiry and pushes notifications in one call. On Pro you can add a second run, e.g. `30 12 * * *` (18:00 IST).
- **Migrations run in the build.** Give Preview deployments their own database, or leave the URL unset for Preview.
- **Request time limit.** Each request is capped at `maxDuration` 60 s, which is enough for a 20,000-row import.

## 3b. Option A frontends only on Vercel

If the backend runs elsewhere (section 1), delete the `backend` service and the `/api` rewrite from `vercel.json`. Then point `/api/(.*)` at your API host with a normal URL rewrite.

Cloudflare: proxy DNS for `dawayein.in`. Public endpoints send `Cache-Control: max-age=60, stale-while-revalidate=300`.

## 4. Android

See `android/README.md`:

- `bash scripts/build-cloud.sh apk` builds in the cloud with EAS.
- `bash scripts/build-local-apk.sh` builds locally with the Android SDK.

## 5. Monitoring

- **Errors:** add `sentry-sdk[fastapi]` and `@sentry/react` / `sentry-expo` with a DSN env var. The hooks are not wired, to avoid shipping a DSN.
- **Logs:** stdout JSON-ish logs go to CloudWatch or Loki.
- **Health:** `/api/v1/admin/metrics` shows API health and the worker heartbeat (Redis key `dawayein:worker:heartbeat`).
