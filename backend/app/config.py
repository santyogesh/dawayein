from functools import lru_cache

import os

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="DAWAYEIN_", extra="ignore")

    env: str = "development"  # development | test | production
    database_url: str = "postgresql+psycopg://dawayein:dawayein@localhost:5432/dawayein"
    redis_url: str = "redis://localhost:6379/0"

    jwt_secret: str = "dev-only-insecure-secret-change-me-in-production"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 30
    refresh_token_days: int = 30
    otp_ttl_seconds: int = 300
    otp_max_attempts: int = 5
    # In development the OTP is returned in the API response (never in production).
    dev_echo_otp: bool = True

    public_base_url: str = "https://dawayein.in"
    cors_origins: str = "http://localhost:5173,http://localhost:5174"

    storage_backend: str = "local"  # local | s3
    storage_local_dir: str = "./var/uploads"
    s3_bucket: str = ""
    s3_endpoint_url: str = ""
    s3_region: str = "ap-south-1"
    signed_url_ttl_seconds: int = 600
    max_upload_mb: int = 5
    clamav_host: str = ""  # optional malware scanning (clamd); disabled when empty

    sms_provider: str = "console"  # console | msg91 (stub)
    expo_push_url: str = "https://exp.host/--/api/v2/push/send"

    # Payments: "manual" (UPI / bank transfer confirmed by an admin) until a gateway is plugged in.
    payment_provider: str = "manual"
    manual_upi_id: str = ""
    manual_payee_name: str = "Dawayein"
    manual_bank_details: str = ""

    rate_limit_auth_per_minute: int = 10
    # Login methods: "password" (mobile + password, no SMS needed) and/or "otp".
    auth_methods: str = "password"
    # Optional bootstrap admin: logging in with these credentials creates/promotes the platform admin.
    admin_mobile: str = ""
    admin_password: str = ""
    # Vercel Cron sends "Authorization: Bearer $CRON_SECRET". Read without the DAWAYEIN_ prefix.
    cron_secret: str = Field(default="", validation_alias="CRON_SECRET")

    @property
    def is_production(self) -> bool:
        return self.env == "production"


# Query parameters libpq/psycopg understands. Providers add others (Supabase "supa=...",
# Prisma "pgbouncer=true", "schema=...") that make psycopg refuse to connect.
_LIBPQ_PARAMS = {
    "sslmode", "sslrootcert", "sslcert", "sslkey", "sslcrl", "channel_binding", "connect_timeout",
    "application_name", "options", "target_session_attrs", "keepalives", "keepalives_idle",
    "keepalives_interval", "keepalives_count", "gssencmode", "sslnegotiation", "tcp_user_timeout",
}


def normalize_db_url(url: str) -> str:
    """Accept the URL shapes Neon/Supabase/Vercel hand out and use the psycopg 3 driver.

    - "postgres://..." / "postgresql://..." would make SQLAlchemy look for psycopg2 (not installed).
    - Surrounding quotes/whitespace from a pasted .env are removed.
    - Unknown query parameters are dropped.
    """
    from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

    url = url.strip().strip('"').strip("'").strip()
    for prefix in ("postgres://", "postgresql://", "postgresql+psycopg2://"):
        if url.startswith(prefix):
            url = "postgresql+psycopg://" + url[len(prefix):]
            break
    parts = urlsplit(url)
    if parts.query:
        q = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k in _LIBPQ_PARAMS]
        url = urlunsplit(parts._replace(query=urlencode(q)))
    return url


def db_connect_args(url: str) -> dict:
    """Transaction-mode poolers (Supabase :6543, PgBouncer) break server-side prepared statements."""
    if ":6543" in url or "pooler" in url or "pgbouncer" in url:
        return {"prepare_threshold": None}
    return {}


def redact_db_url(url: str) -> str:
    import re
    return re.sub(r"://([^:/@]+):[^@]*@", r"://\1:***@", url)


DEFAULT_JWT = "dev-only-insecure-secret-change-me-in-production"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    # Vercel's Neon/Supabase integrations set DATABASE_URL / POSTGRES_URL rather than our prefixed name.
    if "DAWAYEIN_DATABASE_URL" not in os.environ:
        for k in ("DATABASE_URL", "POSTGRES_URL", "POSTGRES_PRISMA_URL"):
            if os.environ.get(k):
                s.database_url = os.environ[k]
                break
    s.database_url = normalize_db_url(s.database_url)
    if "DAWAYEIN_REDIS_URL" not in os.environ:
        for k in ("REDIS_URL", "KV_URL"):
            if os.environ.get(k):
                s.redis_url = os.environ[k]
                break
    if os.environ.get("VERCEL") and s.storage_backend == "local":
        # Vercel functions have a read-only filesystem except /tmp, and /tmp is not shared or durable.
        s.storage_local_dir = "/tmp/dawayein-uploads"
    if s.is_production:
        s.dev_echo_otp = False
    return s


def storage_problem() -> str | None:
    """Not blocking: only file uploads (logo, photos, licence copies) need storage."""
    s = get_settings()
    if os.environ.get("VERCEL") and s.storage_backend != "s3":
        return "File uploads need DAWAYEIN_STORAGE_BACKEND=s3 on Vercel"
    if s.storage_backend == "s3" and not s.s3_bucket:
        return "DAWAYEIN_S3_BUCKET is not set"
    return None


def config_problems() -> list[str]:
    """Blocking misconfiguration in production. Reported by /api/healthz/ready instead of crashing."""
    s = get_settings()
    if not s.is_production:
        return []
    probs = []
    if s.jwt_secret == DEFAULT_JWT or len(s.jwt_secret) < 32:
        probs.append("DAWAYEIN_JWT_SECRET is missing or shorter than 32 characters")
    if "localhost" in s.database_url or "127.0.0.1" in s.database_url:
        probs.append("Database URL not set (set DAWAYEIN_DATABASE_URL or DATABASE_URL)")
    for name, val in (("DATABASE_URL", s.database_url), ("DAWAYEIN_ADMIN_PASSWORD", s.admin_password),
                      ("DAWAYEIN_PUBLIC_BASE_URL", s.public_base_url)):
        if "<" in val or ">" in val or "%3E" in val:
            probs.append(f"{name} still contains a <placeholder> from the template")
    if s.admin_password and len(s.admin_password) < 10:
        probs.append("DAWAYEIN_ADMIN_PASSWORD must be at least 10 characters")
    return probs
