import logging

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

from .config import config_problems, get_settings, storage_problem
from .routers import admin, auth, billing, cron, inventory, pharmacy, public, publications, site
from .security import verify_storage_signature

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

app = FastAPI(
    title="Dawayein API",
    version="1.0.0",
    # Everything the backend serves lives under /api so one public rewrite (/api/*) reaches it on Vercel.
    docs_url="/api/docs",
    redoc_url=None,
    openapi_url="/api/openapi.json",
    description="Multi-tenant pharmacy listing platform for Uttar Pradesh. Public endpoints read only published "
                "stock snapshots. Listing does not certify regulatory compliance.",
)

s = get_settings()
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in s.cors_origins.split(",") if o.strip()],
                   allow_credentials=False, allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    if s.is_production:
        resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return resp


@app.middleware("http")
async def block_when_misconfigured(request: Request, call_next):
    """In production, refuse API calls with a clear 503 instead of crashing with a 500."""
    path = request.url.path
    if path.startswith("/api/") and not path.startswith("/api/healthz"):
        probs = config_problems()
        if probs:
            return JSONResponse({"error": {"code": "server_misconfigured",
                                           "message": "Server setup incomplete: " + "; ".join(probs)}},
                                status_code=503)
    return await call_next(request)


@app.exception_handler(Exception)
async def unhandled_error(request: Request, exc: Exception):
    logging.getLogger("dawayein").exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse({"error": {"code": "server_error",
                                   "message": f"Server error ({type(exc).__name__}). Check the server logs."}},
                        status_code=500)


@app.exception_handler(HTTPException)
async def http_error(_: Request, exc: HTTPException):
    detail = exc.detail if isinstance(exc.detail, dict) else {"code": "error", "message": str(exc.detail)}
    return JSONResponse({"error": detail}, status_code=exc.status_code, headers=getattr(exc, "headers", None))


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError):
    fields = [{"field": ".".join(str(x) for x in e["loc"][1:]), "message": e["msg"]} for e in exc.errors()]
    return JSONResponse({"error": {"code": "validation_error", "message": "Please check the highlighted fields",
                                   "fields": fields}}, status_code=422)


for r in (auth.router, pharmacy.router, inventory.router, publications.router, public.router, admin.router,
          cron.router, billing.router):
    app.include_router(r)


@app.get("/api/healthz/ready", tags=["ops"])
def ready():
    """Setup checklist without secrets: config, database, migrations, seeded admin."""
    from sqlalchemy import func, select, text

    from .db import SessionLocal
    from .models import User

    out = {"config_problems": config_problems(), "database": "unknown", "migrations": "unknown",
           "admin_user_exists": None, "storage_backend": get_settings().storage_backend,
           "cron_secret_set": bool(get_settings().cron_secret),
           "file_uploads": storage_problem() or "ok"}
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
            out["database"] = "ok"
            try:
                cur = db.execute(text("SELECT version_num FROM alembic_version")).scalar()
            except Exception:
                db.rollback()
                cur = None
            from alembic.script import ScriptDirectory
            from alembic.config import Config
            import os
            here = os.path.dirname(os.path.dirname(__file__))
            cfg = Config(os.path.join(here, "alembic.ini"))
            cfg.set_main_option("script_location", os.path.join(here, "alembic"))
            head = ScriptDirectory.from_config(cfg).get_current_head()
            out["migrations"] = "ok" if cur == head else f"not applied (database at {cur or 'empty'}, code expects {head}). Run: alembic upgrade head"
            if cur:
                out["admin_user_exists"] = bool(db.scalar(select(func.count()).select_from(User).where(User.is_super_admin)))
    except Exception as e:  # report, never leak the URL
        out["database"] = f"error: {type(e).__name__}: {str(e).splitlines()[0][:160]}"
    out["ready"] = (not out["config_problems"] and out["database"] == "ok" and out["migrations"] == "ok"
                    and bool(out["admin_user_exists"]))
    return out


@app.get("/healthz", tags=["ops"], include_in_schema=False)
@app.get("/api/healthz", tags=["ops"])
def healthz():
    return {"status": "ok"}


@app.get("/api/v1/files/{key:path}", include_in_schema=False)
def signed_file(key: str, exp: int = Query(...), sig: str = Query(...)):
    """Serves local-storage documents via HMAC-signed, expiring URLs (S3 uses native presigned URLs)."""
    if not verify_storage_signature(key, exp, sig):
        raise HTTPException(403, detail={"code": "link_expired", "message": "This link has expired"})
    from .services.storage import get_storage
    data = get_storage().get(key)
    ctype = "application/pdf" if key.endswith(".pdf") else "image/" + key.rsplit(".", 1)[-1].replace("jpg", "jpeg")
    return Response(data, media_type=ctype, headers={"Cache-Control": "private, no-store"})


# Server-rendered public pharmacy pages (/{slug}, /{slug}/stock, ...). Registered last: its catch-all paths
# must not shadow any API route.
app.include_router(site.router)
