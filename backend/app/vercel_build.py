"""Runs during the Vercel build (see root vercel.json, backend.buildCommand).

1. Applies database migrations (alembic upgrade head) when a real database URL is configured.
2. If DAWAYEIN_SEED_DEMO=1, creates the Sant Medical demo tenant (idempotent) and publishes its stock.

Preview deployments use the Preview environment's variables, so give Preview its own database
(or leave its URL unset to skip migrations there).
"""
import os
import sys

from alembic import command
from alembic.config import Config

from .config import get_settings


def main() -> int:
    s = get_settings()
    if "localhost" in s.database_url or "127.0.0.1" in s.database_url:
        print("[dawayein] No database URL configured for this environment; skipping migrations.")
        return 0
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cfg = Config(os.path.join(here, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(here, "alembic"))
    print("[dawayein] Applying migrations ...")
    command.upgrade(cfg, "head")
    print("[dawayein] Migrations up to date.")
    if os.environ.get("DAWAYEIN_SEED_DEMO") == "1":
        from .seed_demo import seed
        from .models import StockPublication
        from .db import SessionLocal
        with SessionLocal() as db:
            already = db.query(StockPublication).count() > 0
        print("[dawayein] Seeding demo tenant:", seed(publish_snapshot=not already))
    return 0


if __name__ == "__main__":
    sys.exit(main())
