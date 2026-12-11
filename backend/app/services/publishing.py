"""Weekly stock publication.

Operational inventory -> validation -> owner preview -> explicit owner confirmation ->
immutable snapshot (stock_publications + published_inventory) -> public site.

Idempotent: the same (tenant, idempotency_key) returns the original publication.
Concurrency: a per-tenant advisory lock serialises publishes so versions never collide.
"""
import hashlib
import json
from datetime import date, timedelta, timezone
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, selectinload

from ..models import (Medicine, Pharmacist, Pharmacy, PharmacyLicence, PublicationAuditLog, PublishedInventory,
                      StockPublication, Tenant, User)
from ..regulatory import current_config, public_price_fields
from . import plans

IST = timezone(timedelta(hours=5, minutes=30))


def _public_rows(db: Session, tenant: Tenant, cfg: dict) -> list[dict]:
    price_fields = public_price_fields(cfg, tenant.category)
    meds = db.scalars(select(Medicine).options(selectinload(Medicine.inventory))
                      .where(Medicine.tenant_id == tenant.id, Medicine.deleted_at.is_(None))
                      .order_by(Medicine.name, Medicine.id)).all()
    rows = []
    for m in meds:
        rows.append({
            "medicine_id": str(m.id), "name": m.name, "brand_name": m.brand_name, "generic_name": m.generic_name,
            "composition": m.composition, "strength": m.strength, "dosage_form": m.dosage_form,
            "pack_size": m.pack_size, "manufacturer": m.manufacturer, "availability": m.inventory.status,
            "mrp": str(m.mrp) if m.mrp is not None and "mrp" in price_fields else None,
            "selling_price": (str(m.selling_price) if m.selling_price is not None
                              and price_fields & {"mrp", "ptc"} else None),
            "ptr": str(m.ptr) if m.ptr is not None and "ptr" in price_fields else None,
        })
    return rows


def _hash(rows: list[dict]) -> str:
    return hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()


_LICENCE_ATTRS = {"licence_number": "licence_number", "licence_form": "licence_form",
                  "licence_valid_until": "valid_until", "licence_issuing_authority": "issuing_authority"}


def _label(f: str) -> str:
    return f.replace("licence_", "licence ").replace("_", " ")


def readiness(db: Session, tenant: Tenant, cfg: dict) -> list[dict]:
    """Problems with the public profile.

    reported_mandatory fields block publishing; reported_unconfirmed fields only warn.
    """
    issues = []
    ph = db.scalars(select(Pharmacy).where(Pharmacy.tenant_id == tenant.id)).first()
    lic = db.scalars(select(PharmacyLicence).where(PharmacyLicence.tenant_id == tenant.id,
                                                   PharmacyLicence.deleted_at.is_(None))).first()
    pharmacist = db.scalars(select(Pharmacist).where(Pharmacist.tenant_id == tenant.id, Pharmacist.is_primary,
                                                     Pharmacist.deleted_at.is_(None))).first()
    for f, cls in cfg["pharmacy_fields"].items():
        if cls not in ("reported_mandatory", "reported_unconfirmed"):
            continue
        if f in _LICENCE_ATTRS:
            val = getattr(lic, _LICENCE_ATTRS[f], None) if lic else None
        else:
            val = getattr(ph, f, None) if ph else None
        if f == "licence_holder_address" and not val and ph:
            val = ph.address_line  # licence holder may be at the premises
        if not val:
            issues.append({"code": f"missing_{f}", "message": f"Pharmacy {_label(f)} is missing",
                           "blocking": cls == "reported_mandatory"})
    if lic and lic.valid_until and lic.valid_until < date.today():
        issues.append({"code": "licence_expired", "message": "The drug licence validity date has passed",
                       "blocking": False})
    if pharmacist is None:
        issues.append({"code": "missing_pharmacist", "message": "Add the registered pharmacist"})
    else:
        for f, cls in cfg["pharmacist_fields"].items():
            if cls not in ("reported_mandatory", "reported_unconfirmed"):
                continue
            v = pharmacist.photo_document_id if f == "photo" else getattr(pharmacist, f, None)
            if not v:
                issues.append({"code": f"missing_pharmacist_{f}",
                               "message": f"Pharmacist {f.replace('_', ' ')} is missing",
                               "blocking": cls == "reported_mandatory" and f != "photo"})
        if pharmacist.registration_valid_until and pharmacist.registration_valid_until < date.today():
            issues.append({"code": "pharmacist_registration_expired",
                           "message": "The pharmacist's registration validity date has passed", "blocking": False})
    for i in issues:
        i.setdefault("blocking", True)
    return issues


def preview(db: Session, tenant: Tenant, user: User) -> dict:
    cfg_row = current_config(db)
    rows = _public_rows(db, tenant, cfg_row.config)
    last = db.scalars(select(StockPublication).where(StockPublication.tenant_id == tenant.id)
                      .order_by(StockPublication.version.desc()).limit(1)).first()
    prev = {}
    if last:
        prev = {str(p.medicine_id): p.availability for p in db.scalars(
            select(PublishedInventory).where(PublishedInventory.publication_id == last.id))}
    changes = {"added": 0, "removed": 0, "availability_changed": 0}
    cur_ids = set()
    for r in rows:
        cur_ids.add(r["medicine_id"])
        if r["medicine_id"] not in prev:
            changes["added"] += 1
        elif prev[r["medicine_id"]] != r["availability"]:
            changes["availability_changed"] += 1
    changes["removed"] = len(set(prev) - cur_ids)
    issues = readiness(db, tenant, cfg_row.config)
    nxt = plans.next_publish_at(db, tenant.id)
    if nxt:
        issues.append(_plan_limit_issue(db, tenant, nxt))
    db.add(PublicationAuditLog(tenant_id=tenant.id, user_id=user.id, action="preview",
                               detail={"items": len(rows), "issues": [i["code"] for i in issues]}))
    db.commit()
    return {
        "content_hash": _hash(rows), "item_count": len(rows),
        "available_count": sum(1 for r in rows if r["availability"] != "out_of_stock"),
        "out_of_stock_count": sum(1 for r in rows if r["availability"] == "out_of_stock"),
        "changes_since_last": changes, "last_version": last.version if last else 0,
        "issues": issues, "can_publish": not any(i["blocking"] for i in issues) and len(rows) > 0,
        "items": rows[:500], "confirmation_text": confirmation_text(tenant),
        "next_publish_allowed_at": nxt.isoformat() if nxt else None,
    }


def _plan_limit_issue(db: Session, tenant: Tenant, nxt) -> dict:
    feat = plans.features(db, tenant.id)
    how = "once a week" if feat["stock_update"] == "weekly" else "once a day"
    upsell = " Upgrade to Premium for daily updates." if feat["stock_update"] == "weekly" else ""
    return {"code": "plan_publish_limit", "blocking": True, "next_allowed_at": nxt.isoformat(),
            "message": f"Your plan allows a stock update {how}. Next update from "
                       f"{nxt.astimezone(IST):%d %b, %I:%M %p} IST.{upsell}"}


def confirmation_text(tenant: Tenant) -> str:
    return ("I confirm that this stock list reflects the medicines currently available at my pharmacy, "
            "and I approve publishing it on the public website.")


def publish(db: Session, tenant: Tenant, user: User, *, idempotency_key: str, confirmation: str,
            expected_hash: str | None, platform: str | None, ip: str | None) -> tuple[StockPublication, bool]:
    # Serialise publishes per tenant (Postgres advisory xact lock).
    if db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"publish:{tenant.id}"})
    existing = db.scalars(select(StockPublication).where(StockPublication.tenant_id == tenant.id,
                                                         StockPublication.idempotency_key == idempotency_key)).first()
    if existing:
        db.add(PublicationAuditLog(tenant_id=tenant.id, publication_id=existing.id, user_id=user.id,
                                   action="publish_replayed", ip_address=ip))
        db.commit()
        return existing, False
    if tenant.status != "active":
        raise HTTPException(409, detail={"code": "tenant_not_active",
                                         "message": "Your pharmacy must be approved before stock can be published."})
    nxt = plans.next_publish_at(db, tenant.id)
    if nxt:
        issue = _plan_limit_issue(db, tenant, nxt)
        db.add(PublicationAuditLog(tenant_id=tenant.id, user_id=user.id, action="blocked",
                                   detail={"issues": ["plan_publish_limit"]}, ip_address=ip))
        db.commit()
        raise HTTPException(429, detail={"code": "plan_publish_limit", "message": issue["message"],
                                         "next_allowed_at": issue["next_allowed_at"]})
    cfg_row = current_config(db)
    issues = [i for i in readiness(db, tenant, cfg_row.config) if i["blocking"]]
    if issues:
        db.add(PublicationAuditLog(tenant_id=tenant.id, user_id=user.id, action="blocked",
                                   detail={"issues": [i["code"] for i in issues]}, ip_address=ip))
        db.commit()
        raise HTTPException(422, detail={"code": "not_ready", "message": "Complete the required details first",
                                         "issues": issues})
    rows = _public_rows(db, tenant, cfg_row.config)
    if not rows:
        raise HTTPException(422, detail={"code": "empty_inventory", "message": "Add medicines before publishing"})
    h = _hash(rows)
    if expected_hash and expected_hash != h:
        raise HTTPException(409, detail={"code": "inventory_changed",
                                         "message": "Stock changed after you reviewed it. Please review again."})
    version = (db.scalar(select(func.max(StockPublication.version)).where(StockPublication.tenant_id == tenant.id))
               or 0) + 1
    pub = StockPublication(
        tenant_id=tenant.id, version=version, idempotency_key=idempotency_key, content_hash=h, item_count=len(rows),
        available_count=sum(1 for r in rows if r["availability"] != "out_of_stock"), published_by=user.id,
        published_by_name=user.full_name or user.mobile[-4:].rjust(10, "*"), owner_confirmation=confirmation,
        regulatory_config_version=cfg_row.version, client_platform=platform,
    )
    db.add(pub)
    db.flush()
    db.bulk_save_objects([PublishedInventory(
        publication_id=pub.id, tenant_id=tenant.id, medicine_id=r["medicine_id"], name=r["name"],
        brand_name=r["brand_name"], generic_name=r["generic_name"], composition=r["composition"],
        strength=r["strength"], dosage_form=r["dosage_form"], pack_size=r["pack_size"],
        manufacturer=r["manufacturer"], availability=r["availability"],
        mrp=Decimal(r["mrp"]) if r["mrp"] else None,
        selling_price=Decimal(r["selling_price"]) if r["selling_price"] else None,
        ptr=Decimal(r["ptr"]) if r["ptr"] else None) for r in rows])
    db.add(PublicationAuditLog(tenant_id=tenant.id, publication_id=pub.id, user_id=user.id, action="publish",
                               detail={"version": version, "items": len(rows), "hash": h}, ip_address=ip))
    db.commit()
    return pub, True


def latest_publication(db: Session, tenant_id) -> StockPublication | None:
    return db.scalars(select(StockPublication).where(StockPublication.tenant_id == tenant_id)
                      .order_by(StockPublication.version.desc()).limit(1)).first()
