"""Runs during the Vercel build (see root vercel.json, backend.buildCommand).

1. Applies database migrations (alembic upgrade head) when a real database URL is configured.
2. If DAWAYEIN_SEED_DEMO=1, creates the Sant Medical demo tenant (idempotent) and publishes its stock.

Preview deployments use the Preview environment's variables, so give Preview its own database
(or leave its URL unset to skip migrations there).
"""
import os
import sys
import traceback

from .config import get_settings, redact_db_url


def _fail(step: str, e: Exception) -> int:
    url = get_settings().database_url
    msg = str(e).replace(url, redact_db_url(url))
    print("\n" + "=" * 70)
    print(f"[dawayein] BUILD STOPPED during: {step}")
    print(f"[dawayein] {type(e).__name__}: {msg.strip()[:800]}")
    print(f"[dawayein] Database URL in use: {redact_db_url(url)}")
    print("[dawayein] Common fixes: use the provider's *pooled* connection string; check the password;")
    print("           allow connections from anywhere (0.0.0.0/0) in the database's network settings.")
    print("=" * 70 + "\n")
    traceback.print_exc(limit=3)
    return 1


def main() -> int:
    s = get_settings()
    if "localhost" in s.database_url or "127.0.0.1" in s.database_url:
        print("[dawayein] No database URL configured for this environment; skipping migrations.")
        return 0
    print(f"[dawayein] Database: {redact_db_url(s.database_url)}")
    try:
        from alembic import command
        from alembic.config import Config

        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        cfg = Config(os.path.join(here, "alembic.ini"))
        cfg.set_main_option("script_location", os.path.join(here, "alembic"))
        print("[dawayein] Applying migrations ...")
        command.upgrade(cfg, "head")
        print("[dawayein] Migrations up to date.")
    except Exception as e:
        return _fail("database migrations", e)
    if os.environ.get("DAWAYEIN_SEED_DEMO") == "1":
        try:
            from .db import SessionLocal
            from .models import StockPublication
            from .seed_demo import seed
            with SessionLocal() as db:
                already = db.query(StockPublication).count() > 0
            print("[dawayein] Demo tenant:", seed(publish_snapshot=not already))
        except Exception as e:
            return _fail("demo seeding", e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
