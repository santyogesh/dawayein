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

## 3. Frontends (Vercel)

- `public-web` → project root `public-web`, domain `dawayein.in`
- `admin-web` → project root `admin-web`, domain `app.dawayein.in`

Both use `vercel.json` to rewrite `/api/*` to `https://api.dawayein.in`. Edit that file if your API host is different. Alternatively, set `VITE_API_BASE` and add the domain to CORS.

Cloudflare: proxy DNS for `dawayein.in`. Public endpoints send `Cache-Control: max-age=60, stale-while-revalidate=300`.

## 4. Android

See `android/README.md`:

- `bash scripts/build-cloud.sh apk` builds in the cloud with EAS.
- `bash scripts/build-local-apk.sh` builds locally with the Android SDK.

## 5. Monitoring

- **Errors:** add `sentry-sdk[fastapi]` and `@sentry/react` / `sentry-expo` with a DSN env var. The hooks are not wired, to avoid shipping a DSN.
- **Logs:** stdout JSON-ish logs go to CloudWatch or Loki.
- **Health:** `/api/v1/admin/metrics` shows API health and the worker heartbeat (Redis key `dawayein:worker:heartbeat`).
