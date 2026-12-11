"""Platform super-admin API. Every route requires is_super_admin."""
import csv
import io
import uuid
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas
from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import Principal, require_super_admin
from ..freshness import freshness
from ..models import (AuthSession, DocumentStorage, Medicine, Notification, OperationalInventory, Payment, Pharmacist,
                      Pharmacy, PharmacyLicence, PlatformAuditLog, StockImport, StockPublication, Subscription, Tenant,
                      User, UserTenantRole)
from ..regulatory import current_config, merged_with_defaults, new_version
from ..schemas import AdminUserPatch, AnnouncementIn, RegulatoryConfigIn, TenantStatusIn, VerifyIn
from ..services import payments, plans
from ..services.common import audit
from ..services import qr
from ..services.storage import get_storage

router = APIRouter(prefix="/api/v1/admin", tags=["admin"], dependencies=[Depends(require_super_admin)])


def _latest_pub_map(db: Session) -> dict:
    sub = (select(StockPublication.tenant_id, func.max(StockPublication.published_at).label("last"))
           .group_by(StockPublication.tenant_id))
    return dict(db.execute(sub).all())


def _compliance_rows(db: Session) -> list[dict]:
    cfg = current_config(db).config
    last = _latest_pub_map(db)
    rows = []
    for t, ph in db.execute(select(Tenant, Pharmacy).join(Pharmacy, Pharmacy.tenant_id == Tenant.id)
                            .where(Tenant.deleted_at.is_(None))).all():
        lic = db.scalars(select(PharmacyLicence).where(PharmacyLicence.tenant_id == t.id,
                                                       PharmacyLicence.deleted_at.is_(None))).first()
        pharm = db.scalars(select(Pharmacist).where(Pharmacist.tenant_id == t.id, Pharmacist.deleted_at.is_(None),
                                                    Pharmacist.is_primary)).first()
        f = freshness(last.get(t.id), cfg)
        flags = []
        if f["status"] in ("overdue", "never"):
            flags.append("stock_not_published")
        if pharm is None:
            flags.append("missing_pharmacist")
        elif pharm.photo_document_id is None:
            flags.append("missing_pharmacist_photo")
        if lic is None or not lic.licence_number:
            flags.append("missing_licence")
        unverified = [x for x, s in (("licence", lic and lic.verification_status), ("pharmacist", pharm and pharm.verification_status),
                                     ("profile", ph.profile_verification)) if s != "verified"]
        if unverified:
            flags.append("unverified_records")
        if lic and lic.valid_until and lic.valid_until < date.today():
            flags.append("expired_documents")
        rows.append({"tenant_id": str(t.id), "slug": t.slug, "name": ph.name, "district": ph.district,
                     "status": t.status, "licence_number": lic.licence_number if lic else None,
                     "freshness": f["status"], "last_published_at": last[t.id].isoformat() if t.id in last else None,
                     "unverified": unverified, "flags": flags, "is_demo": ph.is_demo})
    return rows


@router.get("/tenants")
def tenants(q: str | None = None, status: str | None = None, district: str | None = None,
            registered_from: date | None = None, registered_to: date | None = None,
            page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100), db: Session = Depends(get_db)):
    base = (select(Tenant, Pharmacy, PharmacyLicence.licence_number)
            .join(Pharmacy, Pharmacy.tenant_id == Tenant.id)
            .outerjoin(PharmacyLicence, PharmacyLicence.tenant_id == Tenant.id)
            .where(Tenant.deleted_at.is_(None)))
    if q:
        like = f"%{q.lower()}%"
        base = base.where(or_(func.lower(Pharmacy.name).like(like), func.lower(PharmacyLicence.licence_number).like(like),
                              func.lower(Pharmacy.district).like(like), func.lower(Pharmacy.locality).like(like),
                              Tenant.slug.like(like)))
    if status:
        base = base.where(Tenant.status == status)
    if district:
        base = base.where(func.lower(Pharmacy.district) == district.lower())
    if registered_from:
        base = base.where(Tenant.created_at >= registered_from)
    if registered_to:
        base = base.where(func.date(Tenant.created_at) <= registered_to)
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    last = _latest_pub_map(db)
    cfg = current_config(db).config
    rows = db.execute(base.order_by(Tenant.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [{"tenant_id": str(t.id), "slug": t.slug, "name": ph.name, "district": ph.district,
                       "locality": ph.locality, "licence_number": ln, "status": t.status, "category": t.category,
                       "created_at": t.created_at.isoformat(), "is_demo": ph.is_demo,
                       "freshness": freshness(last.get(t.id), cfg)["status"]} for t, ph, ln in rows],
            "total": total, "page": page, "page_size": page_size}


@router.get("/tenants/{tenant_id}")
def tenant_detail(tenant_id: uuid.UUID, db: Session = Depends(get_db)):
    t = db.get(Tenant, tenant_id)
    if t is None:
        raise HTTPException(404, detail={"code": "not_found", "message": "Tenant not found"})
    ph = db.scalars(select(Pharmacy).where(Pharmacy.tenant_id == t.id)).one()
    docs = db.scalars(select(DocumentStorage).where(DocumentStorage.tenant_id == t.id,
                                                    DocumentStorage.deleted_at.is_(None))).all()
    lic = db.scalars(select(PharmacyLicence).where(PharmacyLicence.tenant_id == t.id)).all()
    pharm = db.scalars(select(Pharmacist).where(Pharmacist.tenant_id == t.id, Pharmacist.deleted_at.is_(None))).all()
    sub = db.scalars(select(Subscription).where(Subscription.tenant_id == t.id)).first()
    cfg = current_config(db).config
    pubs = db.scalars(select(StockPublication).where(StockPublication.tenant_id == t.id)
                      .order_by(StockPublication.version.desc()).limit(10)).all()
    invs = db.scalars(select(OperationalInventory).join(Medicine, Medicine.id == OperationalInventory.medicine_id)
                      .where(OperationalInventory.tenant_id == t.id, Medicine.deleted_at.is_(None))).all()
    imports = db.scalars(select(StockImport).where(StockImport.tenant_id == t.id)
                         .order_by(StockImport.created_at.desc()).limit(10)).all()
    team = db.execute(select(User, UserTenantRole.role).join(UserTenantRole, UserTenantRole.user_id == User.id)
                      .where(UserTenantRole.tenant_id == t.id)).all()
    activity = db.execute(select(PlatformAuditLog, User.full_name).outerjoin(User, User.id == PlatformAuditLog.actor_user_id)
                          .where(PlatformAuditLog.tenant_id == t.id)
                          .order_by(PlatformAuditLog.created_at.desc()).limit(30)).all()
    total_pubs = db.scalar(select(func.count()).select_from(StockPublication).where(StockPublication.tenant_id == t.id))
    return {
        "tenant_id": str(t.id), "slug": t.slug, "status": t.status, "status_reason": t.status_reason,
        "public_url": qr.pharmacy_url(t.slug), "created_at": t.created_at.isoformat(),
        "locality": ph.locality, "pincode": ph.pincode, "whatsapp": ph.whatsapp, "email": ph.email, "gstin": ph.gstin,
        "is_demo": ph.is_demo,
        "stats": {"medicines": len(invs), "out_of_stock": sum(1 for i in invs if i.status == "out_of_stock"),
                  "low_stock": sum(1 for i in invs if i.status == "low_stock"), "publications": total_pubs,
                  "last_published_at": pubs[0].published_at.isoformat() if pubs else None,
                  "freshness": freshness(pubs[0].published_at if pubs else None, cfg)},
        "publications": [{"id": str(x.id), "version": x.version, "published_at": x.published_at.isoformat(),
                          "item_count": x.item_count, "available_count": x.available_count,
                          "published_by_name": x.published_by_name, "client_platform": x.client_platform} for x in pubs],
        "imports": [{"id": str(x.id), "filename": x.filename, "status": x.status, "total_rows": x.total_rows,
                     "valid_rows": x.valid_rows, "error_rows": x.error_rows, "created_at": x.created_at.isoformat()}
                    for x in imports],
        "team": [{"user_id": str(u.id), "full_name": u.full_name, "mobile": u.mobile, "role": r, "is_active": u.is_active}
                 for u, r in team],
        "activity": [{"action": a.action, "actor": n, "detail": a.detail, "created_at": a.created_at.isoformat()}
                     for a, n in activity],
        "category": t.category, "name": ph.name, "address": ph.address_line, "district": ph.district,
        "phone": ph.phone, "licence_holder_name": ph.licence_holder_name, "profile_verification": ph.profile_verification,
        "licences": [{"id": str(x.id), "number": x.licence_number, "valid_until": x.valid_until.isoformat() if x.valid_until else None,
                      "status": x.verification_status, "document_id": str(x.document_id) if x.document_id else None} for x in lic],
        "pharmacists": [{"id": str(x.id), "name": x.full_name, "registration_number": x.registration_number,
                         "council": x.pharmacy_council, "status": x.verification_status} for x in pharm],
        "documents": [{"id": str(d.id), "kind": d.kind, "scan_status": d.scan_status, "status": d.verification_status,
                       "content_type": d.content_type, "created_at": d.created_at.isoformat()} for d in docs],
        "subscription": {"plan": sub.plan, "status": sub.status, "payment_status": sub.payment_status,
                         "current_period_end": sub.current_period_end.isoformat() if sub and sub.current_period_end else None}
        if sub else None,
    }


@router.get("/tenants/{tenant_id}/compliance")
def tenant_compliance(tenant_id: uuid.UUID, db: Session = Depends(get_db)):
    from ..services.compliance import checklist
    t = db.get(Tenant, tenant_id)
    if t is None:
        raise HTTPException(404, detail={"code": "not_found", "message": "Tenant not found"})
    return checklist(db, t)


@router.patch("/tenants/{tenant_id}/status")
def set_status(tenant_id: uuid.UUID, body: TenantStatusIn, request: Request,
               p: Principal = Depends(require_super_admin), db: Session = Depends(get_db)):
    t = db.get(Tenant, tenant_id)
    if t is None:
        raise HTTPException(404, detail={"code": "not_found", "message": "Tenant not found"})
    old = t.status
    t.status, t.status_reason = body.status, body.reason
    audit(db, "tenant.status_changed", actor=p.user, tenant_id=t.id, detail={"from": old, "to": body.status,
                                                                            "reason": body.reason}, request=request)
    from ..services.notify import notify
    notify(db, t.id, "verification", f"Pharmacy {body.status.replace('_', ' ')}",
           body.reason or f"Your pharmacy status is now {body.status}.", f"status:{body.status}:{datetime.now(timezone.utc):%Y%m%d%H%M%S}")
    db.commit()
    return {"tenant_id": str(t.id), "status": t.status}


@router.post("/verify/{entity}/{entity_id}")
def verify(entity: str, entity_id: uuid.UUID, body: VerifyIn, request: Request,
           p: Principal = Depends(require_super_admin), db: Session = Depends(get_db)):
    model = {"licence": PharmacyLicence, "pharmacist": Pharmacist, "document": DocumentStorage,
             "profile": Pharmacy}.get(entity)
    if model is None:
        raise HTTPException(400, detail={"code": "bad_entity", "message": "Unknown entity"})
    obj = db.get(model, entity_id)
    if obj is None:
        raise HTTPException(404, detail={"code": "not_found", "message": "Not found"})
    if entity == "profile":
        obj.profile_verification = body.status
    else:
        obj.verification_status = body.status
        if entity == "pharmacist":
            obj.verified_at = datetime.now(timezone.utc) if body.status == "verified" else None
    audit(db, f"verify.{entity}", actor=p.user, tenant_id=obj.tenant_id, entity=entity, entity_id=entity_id,
          detail={"status": body.status, "note": body.note}, request=request)
    db.commit()
    return {"ok": True}


@router.get("/documents/{doc_id}/url")
def admin_doc_url(doc_id: uuid.UUID, request: Request, p: Principal = Depends(require_super_admin),
                  db: Session = Depends(get_db)):
    d = db.get(DocumentStorage, doc_id)
    if d is None:
        raise HTTPException(404, detail={"code": "not_found", "message": "Not found"})
    audit(db, "document.viewed", actor=p.user, tenant_id=d.tenant_id, entity="document", entity_id=d.id)
    db.commit()
    return {"url": get_storage().signed_url(d.storage_key, str(request.base_url).rstrip("/"))}


@router.get("/metrics")
def metrics(db: Session = Depends(get_db)):
    by_status = dict(db.execute(select(Tenant.status, func.count()).where(Tenant.deleted_at.is_(None))
                                .group_by(Tenant.status)).all())
    comp = _compliance_rows(db)
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False
    from ..worker import job_health
    return {
        "total_pharmacies": sum(by_status.values()), "active_pharmacies": by_status.get("active", 0),
        "pending_verification": by_status.get("pending_verification", 0),
        "suspended": by_status.get("suspended", 0),
        "overdue_stock_updates": sum(1 for r in comp if r["status"] == "active" and r["freshness"] in ("overdue", "never")),
        "total_medicine_records": db.scalar(select(func.count()).select_from(Medicine).where(Medicine.deleted_at.is_(None))),
        "successful_publications": db.scalar(select(func.count()).select_from(StockPublication)),
        "failed_imports": db.scalar(select(func.count()).select_from(StockImport).where(StockImport.status == "failed")),
        "api_health": "ok" if db_ok else "degraded",
        "job_health": job_health(),
    }


@router.get("/compliance/overview")
def compliance_overview(flag: str | None = Query(None, pattern="^(stock_not_published|missing_pharmacist|missing_pharmacist_photo|missing_licence|unverified_records|expired_documents)$"),
                        db: Session = Depends(get_db)):
    rows = _compliance_rows(db)
    counts: dict[str, int] = {}
    for r in rows:
        for f in r["flags"]:
            counts[f] = counts.get(f, 0) + 1
    if flag:
        rows = [r for r in rows if flag in r["flags"]]
    return {"counts": counts, "items": rows,
            "note": "Flags are based on reported (unverified) UP FSDA requirements and platform rules."}


@router.get("/compliance/report.{fmt}")
def compliance_report(fmt: str, flag: str | None = None, db: Session = Depends(get_db)):
    rows = _compliance_rows(db)
    if flag:
        rows = [r for r in rows if flag in r["flags"]]
    cols = ["name", "slug", "district", "status", "licence_number", "freshness", "last_published_at", "flags"]
    if fmt == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(cols)
        for r in rows:
            w.writerow([";".join(r[c]) if isinstance(r[c], list) else r[c] for c in cols])
        return Response(buf.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="compliance-report.csv"'})
    if fmt == "pdf":
        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=landscape(A4))
        w, h = landscape(A4)
        y = h - 40
        c.setFont("Helvetica-Bold", 14)
        c.drawString(30, y, f"Dawayein compliance report ({datetime.now():%d %b %Y}) - based on reported requirements")
        y -= 25
        c.setFont("Helvetica", 8)
        xs = [30, 190, 300, 380, 450, 570, 630, 720]
        for x, col in zip(xs, cols):
            c.drawString(x, y, col)
        for r in rows:
            y -= 14
            if y < 30:
                c.showPage()
                c.setFont("Helvetica", 8)
                y = h - 40
            for x, col in zip(xs, cols):
                v = r[col]
                c.drawString(x, y, (", ".join(v) if isinstance(v, list) else str(v or "-"))[:40])
        c.save()
        return Response(buf.getvalue(), media_type="application/pdf",
                        headers={"Content-Disposition": 'attachment; filename="compliance-report.pdf"'})
    raise HTTPException(400, detail={"code": "bad_format", "message": "Use csv or pdf"})


@router.get("/subscriptions")
def subscriptions(db: Session = Depends(get_db)):
    rows = db.execute(select(Subscription, Pharmacy.name).join(Pharmacy, Pharmacy.tenant_id == Subscription.tenant_id)).all()
    return [{"tenant_id": str(s.tenant_id), "name": n, "plan": s.plan, "status": s.status,
             "payment_status": s.payment_status, "feature_limits": s.feature_limits,
             "current_period_end": s.current_period_end.isoformat() if s.current_period_end else None} for s, n in rows]


@router.patch("/subscriptions/{tenant_id}")
def update_subscription(tenant_id: uuid.UUID, body: dict, p: Principal = Depends(require_super_admin),
                        db: Session = Depends(get_db)):
    s = db.scalars(select(Subscription).where(Subscription.tenant_id == tenant_id)).first()
    if s is None:
        raise HTTPException(404, detail={"code": "not_found", "message": "No subscription"})
    if "plan" in body and body["plan"] not in (*plans.PLANS, "trial"):
        raise HTTPException(422, detail={"code": "bad_plan", "message": "plan must be trial, base or premium"})
    for k in ("plan", "status", "payment_status", "feature_limits"):
        if k in body:
            setattr(s, k, body[k])
    if "current_period_end" in body:
        s.current_period_end = date.fromisoformat(body["current_period_end"]) if body["current_period_end"] else None
    audit(db, "subscription.updated", actor=p.user, tenant_id=tenant_id, detail=body)
    db.commit()
    return {"ok": True}


@router.get("/regulatory-config/history")
def reg_history(db: Session = Depends(get_db)):
    from ..models import RegulatoryConfig
    current_config(db)
    return [{"version": r.version, "change_note": r.change_note, "created_at": r.created_at.isoformat(), "config": r.config}
            for r in db.scalars(select(RegulatoryConfig).order_by(RegulatoryConfig.version.desc()))]


@router.post("/regulatory-config")
def reg_update(body: RegulatoryConfigIn, p: Principal = Depends(require_super_admin), db: Session = Depends(get_db)):
    for k in ("stock_update_interval_days", "pharmacy_fields", "pharmacist_fields", "public_inventory_fields"):
        if k not in body.config:
            raise HTTPException(422, detail={"code": "bad_config", "message": f"config.{k} is required"})
    row = new_version(db, body.config, body.change_note, p.user.id)
    audit(db, "regulatory_config.updated", actor=p.user, detail={"version": row.version})
    db.commit()
    return {"version": row.version}


@router.get("/audit-logs")
def audit_logs(tenant_id: uuid.UUID | None = None, action: str | None = None, limit: int = Query(100, le=500),
               offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    q = (select(PlatformAuditLog, User.full_name, User.mobile, Pharmacy.name)
         .outerjoin(User, User.id == PlatformAuditLog.actor_user_id)
         .outerjoin(Pharmacy, Pharmacy.tenant_id == PlatformAuditLog.tenant_id)
         .order_by(PlatformAuditLog.created_at.desc()))
    if tenant_id:
        q = q.where(PlatformAuditLog.tenant_id == tenant_id)
    if action:
        q = q.where(PlatformAuditLog.action.like(f"{action}%"))
    return [{"action": a.action, "tenant_id": str(a.tenant_id) if a.tenant_id else None, "pharmacy": pn,
             "actor": n or (m and f"…{m[-4:]}"), "entity": a.entity, "detail": a.detail, "ip_address": a.ip_address,
             "created_at": a.created_at.isoformat()} for a, n, m, pn in db.execute(q.offset(offset).limit(limit))]


def _week_start(d: datetime) -> date:
    d = d.astimezone(timezone.utc).date()
    return d - timedelta(days=d.weekday())


def _weekly(stamps, weeks: int) -> list[dict]:
    today = _week_start(datetime.now(timezone.utc))
    starts = [today - timedelta(weeks=i) for i in range(weeks - 1, -1, -1)]
    counts = {w: 0 for w in starts}
    for ts in stamps:
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        w = _week_start(ts)
        if w in counts:
            counts[w] += 1
    return [{"week": w.isoformat(), "count": counts[w]} for w in starts]


@router.get("/analytics")
def analytics(weeks: int = Query(12, ge=4, le=52), db: Session = Depends(get_db)):
    """Trends and breakdowns for the platform overview page."""
    since = datetime.now(timezone.utc) - timedelta(weeks=weeks)
    reg = db.scalars(select(Tenant.created_at).where(Tenant.deleted_at.is_(None), Tenant.created_at >= since)).all()
    pubs = db.execute(select(StockPublication.published_at, StockPublication.tenant_id)
                      .where(StockPublication.published_at >= since)).all()
    pub_weeks = _weekly([p for p, _ in pubs], weeks)
    active_by_week: dict[str, set] = {}
    for ts, tid in pubs:
        active_by_week.setdefault(_week_start(ts).isoformat(), set()).add(tid)
    for w in pub_weeks:
        w["pharmacies"] = len(active_by_week.get(w["week"], ()))
    comp = _compliance_rows(db)
    fresh: dict[str, int] = {}
    districts: dict[str, dict] = {}
    for r in comp:
        if r["status"] == "active":
            fresh[r["freshness"]] = fresh.get(r["freshness"], 0) + 1
        d = districts.setdefault(r["district"] or "Unknown", {"district": r["district"] or "Unknown", "total": 0,
                                                             "active": 0, "pending": 0, "overdue": 0})
        d["total"] += 1
        d["active"] += r["status"] == "active"
        d["pending"] += r["status"] == "pending_verification"
        d["overdue"] += r["status"] == "active" and r["freshness"] in ("overdue", "never")
    pending = db.execute(select(Tenant, Pharmacy).join(Pharmacy, Pharmacy.tenant_id == Tenant.id)
                         .where(Tenant.status == "pending_verification", Tenant.deleted_at.is_(None))
                         .order_by(Tenant.created_at).limit(10)).all()
    recent = db.execute(select(PlatformAuditLog, User.full_name, Pharmacy.name)
                        .outerjoin(User, User.id == PlatformAuditLog.actor_user_id)
                        .outerjoin(Pharmacy, Pharmacy.tenant_id == PlatformAuditLog.tenant_id)
                        .where(~PlatformAuditLog.action.like("auth.%"))
                        .order_by(PlatformAuditLog.created_at.desc()).limit(12)).all()
    week_ago = datetime.now(timezone.utc) - timedelta(days=7)
    return {
        "registrations": _weekly(reg, weeks), "publications": pub_weeks,
        "freshness": fresh, "districts": sorted(districts.values(), key=lambda d: -d["total"]),
        "pending_queue": [{"tenant_id": str(t.id), "name": ph.name, "district": ph.district,
                           "created_at": t.created_at.isoformat()} for t, ph in pending],
        "recent_activity": [{"action": a.action, "actor": n, "pharmacy": pn, "tenant_id": str(a.tenant_id) if a.tenant_id else None,
                             "created_at": a.created_at.isoformat()} for a, n, pn in recent],
        "users_total": db.scalar(select(func.count()).select_from(User)),
        "users_active_7d": db.scalar(select(func.count(func.distinct(AuthSession.user_id)))
                                     .where(AuthSession.last_used_at >= week_ago)),
        "publications_7d": db.scalar(select(func.count()).select_from(StockPublication)
                                     .where(StockPublication.published_at >= week_ago)),
        "imports_7d": db.scalar(select(func.count()).select_from(StockImport).where(StockImport.created_at >= week_ago)),
    }


# ------------------------------------------------------------------ platform-wide feeds
@router.get("/publications")
def all_publications(page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=100),
                     tenant_id: uuid.UUID | None = None, db: Session = Depends(get_db)):
    base = select(StockPublication, Pharmacy.name, Tenant.slug).join(Pharmacy, Pharmacy.tenant_id == StockPublication.tenant_id) \
        .join(Tenant, Tenant.id == StockPublication.tenant_id)
    if tenant_id:
        base = base.where(StockPublication.tenant_id == tenant_id)
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    rows = db.execute(base.order_by(StockPublication.published_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [{"id": str(p.id), "tenant_id": str(p.tenant_id), "name": n, "slug": slug, "version": p.version,
                       "item_count": p.item_count, "available_count": p.available_count,
                       "published_by_name": p.published_by_name, "client_platform": p.client_platform,
                       "regulatory_config_version": p.regulatory_config_version, "content_hash": p.content_hash,
                       "published_at": p.published_at.isoformat()} for p, n, slug in rows],
            "total": total, "page": page, "page_size": page_size}


@router.get("/imports")
def all_imports(status: str | None = Query(None, pattern="^(validated|applied|failed|cancelled)$"),
                page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=100), db: Session = Depends(get_db)):
    base = select(StockImport, Pharmacy.name).join(Pharmacy, Pharmacy.tenant_id == StockImport.tenant_id)
    if status:
        base = base.where(StockImport.status == status)
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    rows = db.execute(base.order_by(StockImport.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [{"id": str(i.id), "tenant_id": str(i.tenant_id), "name": n, "filename": i.filename,
                       "status": i.status, "total_rows": i.total_rows, "valid_rows": i.valid_rows,
                       "error_rows": i.error_rows, "to_create": i.to_create, "to_update": i.to_update,
                       "created_at": i.created_at.isoformat()} for i, n in rows],
            "total": total, "page": page, "page_size": page_size}


# ------------------------------------------------------------------ users
@router.get("/users")
def users(q: str | None = None, role: str | None = Query(None, pattern="^(super_admin|owner|staff|none)$"),
          page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=100), db: Session = Depends(get_db)):
    base = select(User)
    if q:
        like = f"%{q.lower()}%"
        base = base.where(or_(func.lower(User.full_name).like(like), User.mobile.like(like)))
    if role == "super_admin":
        base = base.where(User.is_super_admin.is_(True))
    elif role in ("owner", "staff"):
        base = base.where(User.id.in_(select(UserTenantRole.user_id).where(UserTenantRole.role == role)))
    elif role == "none":
        base = base.where(User.id.not_in(select(UserTenantRole.user_id)), User.is_super_admin.is_(False))
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    rows = db.scalars(base.order_by(User.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    ids = [u.id for u in rows]
    last = dict(db.execute(select(AuthSession.user_id, func.max(AuthSession.last_used_at))
                           .where(AuthSession.user_id.in_(ids)).group_by(AuthSession.user_id)).all()) if ids else {}
    memberships: dict = {}
    if ids:
        for uid_, tid, r, n in db.execute(select(UserTenantRole.user_id, UserTenantRole.tenant_id, UserTenantRole.role, Pharmacy.name)
                                          .join(Pharmacy, Pharmacy.tenant_id == UserTenantRole.tenant_id)
                                          .where(UserTenantRole.user_id.in_(ids))):
            memberships.setdefault(uid_, []).append({"tenant_id": str(tid), "name": n, "role": r})
    return {"items": [{"id": str(u.id), "mobile": u.mobile, "full_name": u.full_name, "email": u.email,
                       "is_super_admin": u.is_super_admin, "is_active": u.is_active,
                       "has_password": bool(u.password_hash), "created_at": u.created_at.isoformat(),
                       "last_seen_at": last[u.id].isoformat() if u.id in last else None,
                       "pharmacies": memberships.get(u.id, [])} for u in rows],
            "total": total, "page": page, "page_size": page_size}


@router.patch("/users/{user_id}")
def patch_user(user_id: uuid.UUID, body: AdminUserPatch, request: Request,
               p: Principal = Depends(require_super_admin), db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if u is None:
        raise HTTPException(404, detail={"code": "not_found", "message": "User not found"})
    if u.id == p.user.id and (body.is_active is False or body.is_super_admin is False):
        raise HTTPException(400, detail={"code": "self_lockout", "message": "You cannot disable or demote your own account"})
    changes = body.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(u, k, v)
    if body.is_active is False:
        for s_ in db.scalars(select(AuthSession).where(AuthSession.user_id == u.id, AuthSession.revoked_at.is_(None))):
            s_.revoked_at = datetime.now(timezone.utc)
    audit(db, "user.updated", actor=p.user, entity="user", entity_id=u.id, detail=changes, request=request)
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ announcements
@router.post("/announcements")
def announce(body: AnnouncementIn, request: Request, p: Principal = Depends(require_super_admin),
             db: Session = Depends(get_db)):
    """Send an in-app (and push) notice to a chosen set of pharmacies."""
    from ..services.notify import notify
    q = select(Tenant.id).join(Pharmacy, Pharmacy.tenant_id == Tenant.id).where(Tenant.deleted_at.is_(None))
    if body.tenant_ids:
        q = q.where(Tenant.id.in_(body.tenant_ids))
    if body.status:
        q = q.where(Tenant.status == body.status)
    if body.district:
        q = q.where(func.lower(Pharmacy.district) == body.district.lower())
    ids = list(db.scalars(q))
    if body.only_overdue:
        overdue = {r["tenant_id"] for r in _compliance_rows(db) if "stock_not_published" in r["flags"]}
        ids = [i for i in ids if str(i) in overdue]
    key = f"announce:{uuid.uuid4().hex[:12]}"
    sent = sum(1 for tid in ids if notify(db, tid, "announcement", body.title, body.body, key))
    audit(db, "announcement.sent", actor=p.user, detail={"title": body.title, "recipients": sent,
                                                        "filters": body.model_dump(mode="json", exclude={"body"})},
          request=request)
    db.commit()
    return {"recipients": sent}


@router.get("/announcements")
def announcements(db: Session = Depends(get_db)):
    rows = db.scalars(select(PlatformAuditLog).where(PlatformAuditLog.action == "announcement.sent")
                      .order_by(PlatformAuditLog.created_at.desc()).limit(50)).all()
    return [{"title": a.detail.get("title"), "recipients": a.detail.get("recipients"), "filters": a.detail.get("filters"),
             "created_at": a.created_at.isoformat()} for a in rows]


# ------------------------------------------------------------------ payments
@router.get("/payments")
def list_payments(status: str | None = Query(None, pattern="^(created|pending|paid|failed|cancelled)$"),
                  db: Session = Depends(get_db)):
    q = (select(Payment, Pharmacy.name, Tenant.slug).join(Pharmacy, Pharmacy.tenant_id == Payment.tenant_id)
         .join(Tenant, Tenant.id == Payment.tenant_id).order_by(Payment.created_at.desc()).limit(300))
    if status:
        q = q.where(Payment.status == status)
    paid = db.execute(select(Payment.plan, func.count(), func.sum(Payment.amount_paise))
                      .where(Payment.status == "paid").group_by(Payment.plan)).all()
    return {
        "items": [{**payments.payment_out(p), "tenant_id": str(p.tenant_id), "pharmacy": n, "slug": slug}
                  for p, n, slug in db.execute(q).all()],
        "revenue": {plan: {"count": c, "amount_inr": (amt or 0) / 100} for plan, c, amt in paid},
        "awaiting_review": db.scalar(select(func.count()).select_from(Payment).where(Payment.status == "pending")),
    }


class PaymentReviewIn(BaseModel):
    note: str | None = Field(None, max_length=300)
    reference: str | None = Field(None, max_length=60)


@router.post("/payments/{pid}/mark-paid")
def admin_mark_paid(pid: uuid.UUID, body: PaymentReviewIn, request: Request,
                    p: Principal = Depends(require_super_admin), db: Session = Depends(get_db)):
    pay = db.get(Payment, pid)
    if pay is None:
        raise HTTPException(404, detail={"code": "not_found", "message": "Payment not found"})
    payments.mark_paid(db, pay, provider_payment_id=body.reference, reviewer_id=p.user.id, note=body.note)
    audit(db, "payment.marked_paid", actor=p.user, tenant_id=pay.tenant_id, entity="payment", entity_id=pay.id,
          detail={"plan": pay.plan, "reference": pay.provider_payment_id}, request=request)
    db.commit()
    return payments.payment_out(pay)


@router.post("/payments/{pid}/reject")
def admin_reject(pid: uuid.UUID, body: PaymentReviewIn, request: Request,
                 p: Principal = Depends(require_super_admin), db: Session = Depends(get_db)):
    pay = db.get(Payment, pid)
    if pay is None:
        raise HTTPException(404, detail={"code": "not_found", "message": "Payment not found"})
    payments.mark_failed(db, pay, reviewer_id=p.user.id, note=body.note)
    audit(db, "payment.rejected", actor=p.user, tenant_id=pay.tenant_id, entity="payment", entity_id=pay.id,
          detail={"note": body.note}, request=request)
    db.commit()
    return payments.payment_out(pay)


# ------------------------------------------------------------------ platform settings
# A simple switch board over the versioned regulatory config, so flipping one setting
# does not need editing the whole JSON. Each change is a new regulatory config version.
SETTINGS = {"public_show_prices": "public_prices_enabled"}


@router.get("/settings")
def get_settings_(db: Session = Depends(get_db)):
    cfg = merged_with_defaults(current_config(db).config)
    return {k: bool(cfg.get(v, False)) for k, v in SETTINGS.items()}


@router.patch("/settings")
def patch_settings(body: dict, request: Request, p: Principal = Depends(require_super_admin),
                   db: Session = Depends(get_db)):
    if not body or any(k not in SETTINGS or not isinstance(v, bool) for k, v in body.items()):
        raise HTTPException(422, detail={"code": "bad_setting", "message": "Unknown or invalid setting"})
    cfg = merged_with_defaults(current_config(db).config)
    new = {**cfg, **{SETTINGS[k]: v for k, v in body.items()}}
    if new != cfg:
        note = "; ".join(f"{SETTINGS[k]} -> {v}" for k, v in body.items())
        row = new_version(db, new, f"Platform settings: {note}", p.user.id)
        audit(db, "platform_settings.updated", actor=p.user, detail={**body, "version": row.version}, request=request)
        db.commit()
    return get_settings_(db)
