"""Celery worker + beat schedule.

  celery -A app.worker worker -B --loglevel=info
"""
import time

from celery import Celery
from celery.schedules import crontab

from .config import get_settings
from .db import SessionLocal

celery_app = Celery("dawayein", broker=get_settings().redis_url, backend=get_settings().redis_url)
celery_app.conf.timezone = "Asia/Kolkata"
celery_app.conf.beat_schedule = {
    "stock-reminders": {"task": "app.worker.stock_reminders", "schedule": crontab(minute=0, hour="9,18")},
    "document-expiry": {"task": "app.worker.document_expiry", "schedule": crontab(minute=30, hour=9)},
    "push": {"task": "app.worker.push", "schedule": 60.0},
    "heartbeat": {"task": "app.worker.heartbeat", "schedule": 60.0},
}


def _redis():
    import redis
    return redis.Redis.from_url(get_settings().redis_url, socket_connect_timeout=0.3)


@celery_app.task
def heartbeat():
    _redis().set("dawayein:worker:heartbeat", int(time.time()))


@celery_app.task
def stock_reminders():
    from .services.notify import run_stock_reminders
    with SessionLocal() as db:
        return run_stock_reminders(db)


@celery_app.task
def document_expiry():
    from .services.notify import run_document_expiry
    with SessionLocal() as db:
        return run_document_expiry(db)


@celery_app.task
def push():
    from .services.notify import push_pending
    with SessionLocal() as db:
        return push_pending(db)


def job_health() -> dict:
    try:
        hb = _redis().get("dawayein:worker:heartbeat")
    except Exception:
        return {"status": "unknown", "detail": "redis unreachable"}
    if hb is None:
        return {"status": "down", "detail": "no worker heartbeat"}
    age = int(time.time()) - int(hb)
    return {"status": "ok" if age < 180 else "stale", "last_heartbeat_age_s": age}
