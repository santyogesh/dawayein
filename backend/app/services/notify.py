"""Notifications + Expo push. Reminders are informational only; they never create a publication."""
import logging
from datetime import date, datetime, timedelta, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import get_settings
from ..freshness import freshness
from ..models import (AuthSession, DocumentStorage, Notification, NotificationPreference, PharmacyLicence, Tenant,
                      UserTenantRole, utcnow)
from ..regulatory import current_config
from .publishing import latest_publication

log = logging.getLogger("dawayein.notify")

DEFAULT_PREFS = {"stock_due": True, "stock_overdue": True, "import_failed": True, "verification": True,
                 "doc_expiry": True, "billing": True}


def notify(db: Session, tenant_id, kind: str, title: str, body: str, dedupe_key: str) -> Notification | None:
    n = Notification(tenant_id=tenant_id, kind=kind, title=title, body=body, dedupe_key=dedupe_key)
    try:
        with db.begin_nested():
            db.add(n)
            db.flush()
    except IntegrityError:
        return None  # already sent
    return n


def push_pending(db: Session) -> int:
    """Send unsent notifications to registered Expo push tokens of the tenant's users."""
    sent = 0
    pending = db.scalars(select(Notification).where(Notification.push_sent_at.is_(None))
                         .order_by(Notification.created_at).limit(500)).all()
    for n in pending:
        user_ids = db.scalars(select(UserTenantRole.user_id).where(UserTenantRole.tenant_id == n.tenant_id)).all()
        msgs = []
        for uid_ in user_ids:
            pref = db.scalars(select(NotificationPreference).where(NotificationPreference.user_id == uid_,
                                                                   NotificationPreference.tenant_id == n.tenant_id)).first()
            prefs = {**DEFAULT_PREFS, **(pref.prefs if pref else {})}
            if not prefs.get(n.kind, True):
                continue
            tokens = db.scalars(select(AuthSession.push_token).where(
                AuthSession.user_id == uid_, AuthSession.revoked_at.is_(None), AuthSession.push_token.is_not(None))).all()
            msgs += [{"to": t, "title": n.title, "body": n.body, "data": {"kind": n.kind}} for t in tokens]
        if msgs and get_settings().env != "test":
            try:
                httpx.post(get_settings().expo_push_url, json=msgs, timeout=10)
            except httpx.HTTPError as e:
                log.warning("push failed: %s", e)
                continue
        n.push_sent_at = utcnow()
        sent += 1
    db.commit()
    return sent


def run_stock_reminders(db: Session, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    cfg = current_config(db).config
    counts = {"due": 0, "overdue": 0, "never": 0}
    for t in db.scalars(select(Tenant).where(Tenant.status == "active", Tenant.deleted_at.is_(None))):
        pub = latest_publication(db, t.id)
        f = freshness(pub.published_at if pub else None, cfg, now)
        week = now.strftime("%G-W%V")
        if f["status"] == "due":
            if notify(db, t.id, "stock_due", "Weekly stock update due",
                      "Open Dawayein and publish this week's stock list.", f"due:{week}"):
                counts["due"] += 1
        elif f["status"] in ("overdue", "never"):
            if notify(db, t.id, "stock_overdue", "Stock update overdue",
                      "Your public stock list is out of date. Customers will see a warning until you publish.",
                      f"overdue:{now.date().isoformat()}"):
                counts["overdue" if f["status"] == "overdue" else "never"] += 1
    db.commit()
    return counts


def run_document_expiry(db: Session, days_ahead: int = 30) -> int:
    n = 0
    soon = date.today() + timedelta(days=days_ahead)
    for lic in db.scalars(select(PharmacyLicence).where(PharmacyLicence.valid_until.is_not(None),
                                                        PharmacyLicence.valid_until <= soon,
                                                        PharmacyLicence.deleted_at.is_(None))):
        if notify(db, lic.tenant_id, "doc_expiry", "Drug licence expiring",
                  f"Licence {lic.licence_number} is valid until {lic.valid_until:%d %b %Y}. Upload the renewed licence.",
                  f"lic:{lic.id}:{lic.valid_until}"):
            n += 1
    for d in db.scalars(select(DocumentStorage).where(DocumentStorage.expires_on.is_not(None),
                                                      DocumentStorage.expires_on <= soon,
                                                      DocumentStorage.deleted_at.is_(None))):
        if d.tenant_id and notify(db, d.tenant_id, "doc_expiry", "Document expiring",
                                  f"A {d.kind} document expires on {d.expires_on:%d %b %Y}.", f"doc:{d.id}:{d.expires_on}"):
            n += 1
    db.commit()
    return n
