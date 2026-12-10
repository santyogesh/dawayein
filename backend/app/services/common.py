import logging
import re
import unicodedata

from fastapi import Request
from sqlalchemy.orm import Session

from ..models import PlatformAuditLog

log = logging.getLogger("dawayein")


def audit(db: Session, action: str, *, actor=None, tenant_id=None, entity=None, entity_id=None,
          detail: dict | None = None, request: Request | None = None) -> None:
    db.add(PlatformAuditLog(
        actor_user_id=getattr(actor, "id", actor), tenant_id=tenant_id, action=action, entity=entity,
        entity_id=str(entity_id) if entity_id else None, detail=detail or {},
        ip_address=request.client.host if request and request.client else None,
    ))


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text[:60] or "pharmacy"


def norm(s: str | None) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def medicine_dedupe_key(name: str, strength: str | None, dosage_form: str | None, manufacturer: str | None,
                        pack_size: str | None = None) -> str:
    return "|".join(norm(x) for x in (name, strength, dosage_form, manufacturer, pack_size))[:400]


def send_sms(mobile: str, text: str) -> None:
    """SMS provider hook. Console in dev; plug MSG91/Twilio etc. via DAWAYEIN_SMS_PROVIDER."""
    log.info("SMS to %s: %s", mobile[-4:].rjust(10, "*"), text)
