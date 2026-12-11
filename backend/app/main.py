import logging

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

from .config import get_settings
from .routers import admin, auth, cron, inventory, pharmacy, public, publications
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
          cron.router):
    app.include_router(r)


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
