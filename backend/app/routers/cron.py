"""Scheduled jobs as HTTP endpoints.

On Vercel there is no long-running Celery beat, so Vercel Cron calls these paths
(GET, "Authorization: Bearer $CRON_SECRET"). With Docker, Celery beat runs the same
functions (see worker.py), so both deployments share one implementation.
"""
import hmac
import time

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..services.notify import push_pending, run_document_expiry, run_stock_reminders

router = APIRouter(prefix="/api/v1/internal/cron", tags=["cron"], include_in_schema=False)


def require_cron(authorization: str | None = Header(default=None)) -> None:
    secret = get_settings().cron_secret
    if not secret:
        raise HTTPException(503, detail={"code": "cron_disabled", "message": "CRON_SECRET is not configured"})
    if not authorization or not hmac.compare_digest(authorization, f"Bearer {secret}"):
        raise HTTPException(401, detail={"code": "unauthorized", "message": "Bad cron credentials"})


def _heartbeat() -> None:
    try:
        from ..worker import _redis
        _redis().set("dawayein:worker:heartbeat", int(time.time()))
    except Exception:
        pass  # Redis is optional for cron mode


@router.get("/daily", dependencies=[Depends(require_cron)])
def daily(db: Session = Depends(get_db)):
    """Single daily job, so it fits the Vercel Hobby limit (each cron at most once a day)."""
    res = run_stock_reminders(db)
    n = run_document_expiry(db)
    sent = push_pending(db)
    _heartbeat()
    return {"reminders": res, "documents_notified": n, "pushed": sent}


@router.get("/stock-reminders", dependencies=[Depends(require_cron)])
def stock_reminders(db: Session = Depends(get_db)):
    res = run_stock_reminders(db)
    sent = push_pending(db)
    _heartbeat()
    return {"reminders": res, "pushed": sent}


@router.get("/document-expiry", dependencies=[Depends(require_cron)])
def document_expiry(db: Session = Depends(get_db)):
    n = run_document_expiry(db)
    sent = push_pending(db)
    _heartbeat()
    return {"notified": n, "pushed": sent}


@router.get("/push", dependencies=[Depends(require_cron)])
def push(db: Session = Depends(get_db)):
    sent = push_pending(db)
    _heartbeat()
    return {"pushed": sent}
