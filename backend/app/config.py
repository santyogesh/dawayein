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

    rate_limit_auth_per_minute: int = 10
    # Vercel Cron sends "Authorization: Bearer $CRON_SECRET". Read without the DAWAYEIN_ prefix.
    cron_secret: str = Field(default="", validation_alias="CRON_SECRET")

    @property
    def is_production(self) -> bool:
        return self.env == "production"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if os.environ.get("VERCEL") and s.storage_backend == "local":
        # Vercel functions have a read-only filesystem except /tmp, and /tmp is not shared or durable.
        # Use DAWAYEIN_STORAGE_BACKEND=s3 for real deployments.
        s.storage_local_dir = "/tmp/dawayein-uploads"
    if s.is_production:
        assert s.jwt_secret != "dev-only-insecure-secret-change-me-in-production", "Set DAWAYEIN_JWT_SECRET"
        s.dev_echo_otp = False
        if os.environ.get("VERCEL"):
            assert s.storage_backend == "s3", "On Vercel set DAWAYEIN_STORAGE_BACKEND=s3 (local disk is ephemeral)"
    return s
