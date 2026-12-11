import uuid
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import Principal, TenantContext, get_principal, get_tenant_context, require_owner
from ..freshness import freshness
from ..models import (AuthSession, DocumentStorage, Medicine, MedicineBatch, Notification, NotificationPreference,
                      OperationalInventory, Pharmacist, Pharmacy, PharmacyLicence, PlatformAuditLog, StockImport,
                      StockPublication, Subscription, Tenant, User, UserTenantRole)
from ..regulatory import current_config
from ..schemas import (RESERVED_SLUGS, SENSITIVE_PROFILE_FIELDS, LicenceIn, LicenceOut, PharmacistIn, PharmacistOut, PharmacyCreate,
                       PharmacyUpdate, TeamMemberIn)
from ..security import hash_secret
from .. import site_templates
from ..services import plans, qr
from ..services.common import audit, slugify
from ..services.notify import DEFAULT_PREFS
from ..services.publishing import latest_publication, preview
from ..services.storage import get_storage, make_key, read_and_validate, sha256_bytes

router = APIRouter(prefix="/api/v1/pharmacies", tags=["pharmacy"])


def _pharmacy(db: Session, tenant_id) -> Pharmacy:
    return db.scalars(select(Pharmacy).where(Pharmacy.tenant_id == tenant_id)).one()


def _unique_slug(db: Session, base: str) -> str:
    slug, n = base, 2
    while db.scalar(select(Tenant.id).where(Tenant.slug == slug)):
        slug = f"{base}-{n}"
        n += 1
    return slug


def pharmacy_dict(db: Session, ctx_tenant: Tenant) -> dict:
    ph = _pharmacy(db, ctx_tenant.id)
    lic = db.scalars(select(PharmacyLicence).where(PharmacyLicence.tenant_id == ctx_tenant.id,
                                                   PharmacyLicence.deleted_at.is_(None))).all()
    pharmacists = db.scalars(select(Pharmacist).where(Pharmacist.tenant_id == ctx_tenant.id,
                                                      Pharmacist.deleted_at.is_(None))).all()
    return {
        "tenant_id": str(ctx_tenant.id), "slug": ctx_tenant.slug, "status": ctx_tenant.status,
        "status_reason": ctx_tenant.status_reason, "category": ctx_tenant.category,
        "public_url": qr.pharmacy_url(ctx_tenant.slug),
        **{c: getattr(ph, c) for c in ("name", "licence_holder_name", "licence_holder_address", "address_line",
                                       "locality", "district", "state", "pincode", "phone", "whatsapp", "email",
                                       "business_hours", "gstin", "profile_verification", "is_demo")},
        "latitude": float(ph.latitude) if ph.latitude is not None else None,
        "longitude": float(ph.longitude) if ph.longitude is not None else None,
        "logo_document_id": str(ph.logo_document_id) if ph.logo_document_id else None,
        "theme": ph.theme,
        # the template visitors see now (classic unless Premium and one was picked)
        "site_template": site_templates.chosen_id(ph.theme, plans.features(db, ctx_tenant.id)["custom_theme"]),
        "plan": plans.plan_summary(db, ctx_tenant.id),
        "licences": [LicenceOut.model_validate(x).model_dump(mode="json") for x in lic],
        "pharmacists": [PharmacistOut.model_validate(x).model_dump(mode="json") for x in pharmacists],
    }


@router.post("", status_code=201)
def create_pharmacy(body: PharmacyCreate, request: Request, p: Principal = Depends(get_principal),
                    db: Session = Depends(get_db)):
    """Onboard a new pharmacy. It starts as pending_verification until a platform admin approves it."""
    if db.scalar(select(func.count()).select_from(UserTenantRole).where(UserTenantRole.user_id == p.user.id)) >= 5:
        raise HTTPException(400, detail={"code": "limit", "message": "Account pharmacy limit reached"})
    slug = body.slug or slugify(body.name)
    if slug in RESERVED_SLUGS or len(slug) < 3:
        slug = f"{slug}-pharmacy"
    if body.slug and db.scalar(select(Tenant.id).where(Tenant.slug == slug)):
        raise HTTPException(409, detail={"code": "slug_taken", "message": "That web address is taken"})
    slug = _unique_slug(db, slug)
    t = Tenant(slug=slug, category=body.category)
    db.add(t)
    db.flush()
    db.add(Pharmacy(tenant_id=t.id, name=body.name, licence_holder_name=body.licence_holder_name,
                    licence_holder_address=body.licence_holder_address, address_line=body.address_line,
                    locality=body.locality, district=body.district, pincode=body.pincode, phone=body.phone,
                    whatsapp=body.phone))
    db.add(PharmacyLicence(tenant_id=t.id, licence_number=body.licence_number))
    db.add(UserTenantRole(user_id=p.user.id, tenant_id=t.id, role="owner"))
    db.add(Subscription(tenant_id=t.id, plan="trial", status="trialing", feature_limits={"max_medicines": 5000}))
    audit(db, "tenant.created", actor=p.user, tenant_id=t.id, request=request)
    db.commit()
    return {"tenant_id": str(t.id), "slug": slug, "status": t.status}


@router.get("/mine")
def my_pharmacies(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    rows = db.execute(select(Tenant, Pharmacy.name, UserTenantRole.role)
                      .join(UserTenantRole, UserTenantRole.tenant_id == Tenant.id)
                      .join(Pharmacy, Pharmacy.tenant_id == Tenant.id)
                      .where(UserTenantRole.user_id == p.user.id, Tenant.deleted_at.is_(None))).all()
    return [{"tenant_id": str(t.id), "slug": t.slug, "name": n, "role": r, "status": t.status} for t, n, r in rows]


@router.get("/me")
def get_me(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    return pharmacy_dict(db, ctx.tenant)


@router.patch("/me")
def patch_me(body: PharmacyUpdate, request: Request, ctx: TenantContext = Depends(require_owner),
             db: Session = Depends(get_db)):
    ph = _pharmacy(db, ctx.tenant_id)
    changes = body.model_dump(exclude_unset=True)
    sensitive = [k for k in changes if k in SENSITIVE_PROFILE_FIELDS and changes[k] != getattr(ph, k)]
    for k, v in changes.items():
        setattr(ph, k, v)
    if sensitive:
        ph.profile_verification = "pending"
    audit(db, "pharmacy.updated", actor=ctx.user, tenant_id=ctx.tenant_id, detail={"fields": list(changes),
                                                                                  "reverify": sensitive},
          request=request)
    db.commit()
    return pharmacy_dict(db, ctx.tenant)


@router.get("/me/dashboard")
def dashboard(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    cfg = current_config(db).config
    pub = latest_publication(db, ctx.tenant_id)
    q = (select(OperationalInventory).join(Medicine, Medicine.id == OperationalInventory.medicine_id)
         .where(OperationalInventory.tenant_id == ctx.tenant_id, Medicine.deleted_at.is_(None)))
    invs = db.scalars(q).all()
    total = len(invs)
    oos = sum(1 for i in invs if i.status == "out_of_stock")
    pending_changes = sum(1 for i in invs if pub is None or i.last_modified_at > pub.published_at)
    ph = _pharmacy(db, ctx.tenant_id)
    return {
        "pharmacy_name": ph.name, "public_url": qr.pharmacy_url(ctx.tenant.slug), "tenant_status": ctx.tenant.status,
        "freshness": freshness(pub.published_at if pub else None, cfg),
        "last_published_at": pub.published_at.isoformat() if pub else None,
        "last_version": pub.version if pub else 0,
        "total_medicines": total, "available_medicines": total - oos, "out_of_stock_medicines": oos,
        "changes_awaiting_publication": pending_changes,
        "unread_notifications": db.scalar(select(func.count()).select_from(Notification).where(
            Notification.tenant_id == ctx.tenant_id, Notification.read_at.is_(None))),
    }


# ------------------------------------------------------------------ website template (Premium)
class ThemeIn(BaseModel):
    template: str = Field(max_length=30)


@router.put("/me/theme")
def put_theme(request: Request, body: ThemeIn | None = None, ctx: TenantContext = Depends(require_owner),
              db: Session = Depends(get_db)):
    """Pick the public website template (see GET /public/site-templates), or go back to the default
    with a null body. Any template other than the default needs a current Premium plan."""
    if body is not None and body.template not in site_templates.TEMPLATES:
        raise HTTPException(422, detail={"code": "unknown_template", "message": "Unknown website template"})
    if body is not None and body.template != site_templates.DEFAULT_TEMPLATE \
            and not plans.features(db, ctx.tenant_id)["custom_theme"]:
        raise HTTPException(402, detail={"code": "plan_required",
                                         "message": "Website templates are part of the Premium plan."})
    ph = _pharmacy(db, ctx.tenant_id)
    ph.theme = {"template": body.template} if body and body.template != site_templates.DEFAULT_TEMPLATE else None
    audit(db, "pharmacy.theme_updated", actor=ctx.user, tenant_id=ctx.tenant_id, request=request)
    db.commit()
    return {"theme": ph.theme}


# ------------------------------------------------------------------ licences & pharmacists
@router.put("/me/licence")
def upsert_licence(body: LicenceIn, request: Request, ctx: TenantContext = Depends(require_owner),
                   db: Session = Depends(get_db)):
    lic = db.scalars(select(PharmacyLicence).where(PharmacyLicence.tenant_id == ctx.tenant_id,
                                                   PharmacyLicence.deleted_at.is_(None))).first()
    if lic is None:
        lic = PharmacyLicence(tenant_id=ctx.tenant_id, licence_number=body.licence_number)
        db.add(lic)
    for k, v in body.model_dump().items():
        setattr(lic, k, v)
    lic.verification_status = "pending"  # sensitive -> re-verify
    audit(db, "licence.updated", actor=ctx.user, tenant_id=ctx.tenant_id, request=request)
    db.commit()
    return LicenceOut.model_validate(lic)


@router.post("/me/pharmacists", response_model=PharmacistOut, status_code=201)
def add_pharmacist(body: PharmacistIn, ctx: TenantContext = Depends(require_owner), db: Session = Depends(get_db)):
    if body.is_primary:
        for x in db.scalars(select(Pharmacist).where(Pharmacist.tenant_id == ctx.tenant_id)):
            x.is_primary = False
    ph = Pharmacist(tenant_id=ctx.tenant_id, **body.model_dump(), verification_status="pending")
    db.add(ph)
    audit(db, "pharmacist.added", actor=ctx.user, tenant_id=ctx.tenant_id)
    db.commit()
    return ph


@router.patch("/me/pharmacists/{pid}", response_model=PharmacistOut)
def update_pharmacist(pid: uuid.UUID, body: PharmacistIn, ctx: TenantContext = Depends(require_owner),
                      db: Session = Depends(get_db)):
    ph = db.scalars(select(Pharmacist).where(Pharmacist.id == pid, Pharmacist.tenant_id == ctx.tenant_id,
                                             Pharmacist.deleted_at.is_(None))).first()
    if ph is None:
        raise HTTPException(404, detail={"code": "not_found", "message": "Pharmacist not found"})
    for k, v in body.model_dump().items():
        setattr(ph, k, v)
    ph.verification_status = "pending"
    ph.verified_at = None
    db.commit()
    return ph


@router.post("/me/documents", status_code=201)
async def upload_document(request: Request, kind: str = Form(...), pharmacist_id: uuid.UUID | None = Form(None),
                          file: UploadFile = File(...), ctx: TenantContext = Depends(require_owner),
                          db: Session = Depends(get_db)):
    if kind not in {"logo", "pharmacist_photo", "licence", "pharmacist_registration", "other"}:
        raise HTTPException(400, detail={"code": "bad_kind", "message": "Unknown document kind"})
    data, scan = await read_and_validate(file)
    key = make_key(ctx.tenant_id, kind, file.content_type)
    get_storage().put(key, data, file.content_type)
    doc = DocumentStorage(tenant_id=ctx.tenant_id, uploaded_by=ctx.user.id, kind=kind, storage_key=key,
                          content_type=file.content_type, size_bytes=len(data), sha256=sha256_bytes(data),
                          is_public=kind in {"logo", "pharmacist_photo"}, scan_status=scan)
    db.add(doc)
    db.flush()
    if kind == "logo":
        _pharmacy(db, ctx.tenant_id).logo_document_id = doc.id
    if kind == "pharmacist_photo":
        ph = db.scalars(select(Pharmacist).where(Pharmacist.tenant_id == ctx.tenant_id,
                                                 Pharmacist.id == pharmacist_id)).first() if pharmacist_id else None
        if ph is None:
            raise HTTPException(400, detail={"code": "pharmacist_required", "message": "Choose the pharmacist"})
        ph.photo_document_id = doc.id
        ph.verification_status = "pending"
    if kind == "licence":
        lic = db.scalars(select(PharmacyLicence).where(PharmacyLicence.tenant_id == ctx.tenant_id)).first()
        if lic:
            lic.document_id = doc.id
            lic.verification_status = "pending"
    audit(db, "document.uploaded", actor=ctx.user, tenant_id=ctx.tenant_id, entity="document", entity_id=doc.id,
          detail={"kind": kind}, request=request)
    db.commit()
    return {"id": str(doc.id), "kind": kind, "scan_status": scan}


@router.get("/me/documents/{doc_id}/url")
def document_url(doc_id: uuid.UUID, request: Request, ctx: TenantContext = Depends(get_tenant_context),
                 db: Session = Depends(get_db)):
    doc = db.scalars(select(DocumentStorage).where(DocumentStorage.id == doc_id,
                                                   DocumentStorage.tenant_id == ctx.tenant_id)).first()
    if doc is None:
        raise HTTPException(404, detail={"code": "not_found", "message": "Document not found"})
    return {"url": get_storage().signed_url(doc.storage_key, str(request.base_url).rstrip("/"))}


# ------------------------------------------------------------------ QR
def _lic_no(db, tenant_id):
    lic = db.scalars(select(PharmacyLicence).where(PharmacyLicence.tenant_id == tenant_id)).first()
    return lic.licence_number if lic else None


@router.get("/me/qr.png")
def qr_png(ctx: TenantContext = Depends(get_tenant_context)):
    return Response(qr.png(qr.pharmacy_url(ctx.tenant.slug)), media_type="image/png",
                    headers={"Content-Disposition": f'attachment; filename="{ctx.tenant.slug}-qr.png"'})


@router.get("/me/qr.svg")
def qr_svg(ctx: TenantContext = Depends(get_tenant_context)):
    return Response(qr.svg(qr.pharmacy_url(ctx.tenant.slug)), media_type="image/svg+xml",
                    headers={"Content-Disposition": f'attachment; filename="{ctx.tenant.slug}-qr.svg"'})


@router.get("/me/qr-poster.pdf")
def qr_poster(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    ph = _pharmacy(db, ctx.tenant_id)
    return Response(qr.poster_pdf(qr.pharmacy_url(ctx.tenant.slug), ph.name, _lic_no(db, ctx.tenant_id)),
                    media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{ctx.tenant.slug}-poster.pdf"'})


# ------------------------------------------------------------------ notifications
@router.get("/me/notifications")
def notifications(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    rows = db.scalars(select(Notification).where(Notification.tenant_id == ctx.tenant_id)
                      .order_by(Notification.created_at.desc()).limit(50)).all()
    return [{"id": str(n.id), "kind": n.kind, "title": n.title, "body": n.body, "read": n.read_at is not None,
             "created_at": n.created_at.isoformat()} for n in rows]


@router.get("/me/notification-preferences")
def get_prefs(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    p = db.scalars(select(NotificationPreference).where(NotificationPreference.user_id == ctx.user.id,
                                                        NotificationPreference.tenant_id == ctx.tenant_id)).first()
    return {**DEFAULT_PREFS, **(p.prefs if p else {})}


@router.put("/me/notification-preferences")
def put_prefs(prefs: dict[str, bool], ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    prefs = {k: v for k, v in prefs.items() if k in DEFAULT_PREFS}
    p = db.scalars(select(NotificationPreference).where(NotificationPreference.user_id == ctx.user.id,
                                                        NotificationPreference.tenant_id == ctx.tenant_id)).first()
    if p is None:
        p = NotificationPreference(user_id=ctx.user.id, tenant_id=ctx.tenant_id, prefs={})
        db.add(p)
    p.prefs = {**(p.prefs or {}), **prefs}
    db.commit()
    return {**DEFAULT_PREFS, **p.prefs}


@router.get("/me/readiness")
def readiness(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    pv = preview(db, ctx.tenant, ctx.user)
    return {"issues": pv["issues"], "can_publish": pv["can_publish"]}


@router.post("/me/notifications/read-all")
def read_all(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    n = 0
    for x in db.scalars(select(Notification).where(Notification.tenant_id == ctx.tenant_id, Notification.read_at.is_(None))):
        x.read_at = now
        n += 1
    db.commit()
    return {"marked": n}


# ------------------------------------------------------------------ insights for the owner dashboard
def _week_start(d: datetime) -> date:
    d = d.astimezone(timezone.utc).date()
    return d - timedelta(days=d.weekday())


@router.get("/me/insights")
def insights(weeks: int = 12, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    """Everything the owner dashboard shows besides the headline numbers."""
    weeks = max(4, min(weeks, 52))
    now = datetime.now(timezone.utc)
    this_week = _week_start(now)
    starts = [this_week - timedelta(weeks=i) for i in range(weeks - 1, -1, -1)]
    pubs = db.scalars(select(StockPublication).where(StockPublication.tenant_id == ctx.tenant_id,
                                                     StockPublication.published_at >= datetime.combine(starts[0], datetime.min.time(), timezone.utc))
                      ).all()
    by_week: dict[date, list] = {}
    for x in pubs:
        by_week.setdefault(_week_start(x.published_at), []).append(x)
    joined = _week_start(ctx.tenant.created_at)
    timeline = [{"week": w.isoformat(), "published": bool(by_week.get(w)), "count": len(by_week.get(w, [])),
                 "before_joining": w < joined,
                 "items": max((p.item_count for p in by_week.get(w, [])), default=0)} for w in starts]
    streak = 0
    for w in reversed(timeline[:-1] if not timeline[-1]["published"] else timeline):
        if not w["published"]:
            break
        streak += 1

    rows = db.execute(select(Medicine, OperationalInventory).join(OperationalInventory, OperationalInventory.medicine_id == Medicine.id)
                      .where(Medicine.tenant_id == ctx.tenant_id, Medicine.deleted_at.is_(None))).all()
    low = sorted(((m, i) for m, i in rows if i.status == "low_stock"), key=lambda r: r[1].quantity)
    out = [(m, i) for m, i in rows if i.status == "out_of_stock"]
    item = lambda m, i: {"id": str(m.id), "name": m.name, "strength": m.strength, "manufacturer": m.manufacturer,  # noqa: E731
                         "quantity": i.quantity, "threshold": i.low_stock_threshold, "status": i.status}
    forms: dict[str, int] = {}
    makers: dict[str, int] = {}
    for m, _ in rows:
        forms[(m.dosage_form or "Other").strip().title()] = forms.get((m.dosage_form or "Other").strip().title(), 0) + 1
        if m.manufacturer:
            makers[m.manufacturer.strip()] = makers.get(m.manufacturer.strip(), 0) + 1
    horizon = date.today() + timedelta(days=90)
    exp = db.execute(select(MedicineBatch, Medicine.name).join(Medicine, Medicine.id == MedicineBatch.medicine_id)
                     .where(MedicineBatch.tenant_id == ctx.tenant_id, MedicineBatch.deleted_at.is_(None),
                            Medicine.deleted_at.is_(None), MedicineBatch.quantity > 0,
                            MedicineBatch.expiry_date.is_not(None), MedicineBatch.expiry_date <= horizon)
                     .order_by(MedicineBatch.expiry_date).limit(50)).all()
    activity = db.execute(select(PlatformAuditLog, User.full_name).outerjoin(User, User.id == PlatformAuditLog.actor_user_id)
                          .where(PlatformAuditLog.tenant_id == ctx.tenant_id)
                          .order_by(PlatformAuditLog.created_at.desc()).limit(10)).all()
    lic = db.scalars(select(PharmacyLicence).where(PharmacyLicence.tenant_id == ctx.tenant_id,
                                                   PharmacyLicence.deleted_at.is_(None))).first()
    sub = db.scalars(select(Subscription).where(Subscription.tenant_id == ctx.tenant_id)).first()
    pv = preview(db, ctx.tenant, ctx.user)
    return {
        "timeline": timeline, "streak_weeks": streak,
        "weeks_published": sum(1 for w in timeline if w["published"]),
        "weeks": sum(1 for w in timeline if not w["before_joining"]),
        "low_stock": [item(m, i) for m, i in low[:15]], "low_stock_count": len(low),
        "out_of_stock": [item(m, i) for m, i in out[:15]], "out_of_stock_count": len(out),
        "expiring": [{"medicine_id": str(b.medicine_id), "name": n, "batch_number": b.batch_number,
                      "expiry_date": b.expiry_date.isoformat(), "quantity": b.quantity,
                      "expired": b.expiry_date < date.today()} for b, n in exp],
        "dosage_forms": sorted(({"label": k, "count": v} for k, v in forms.items()), key=lambda x: -x["count"])[:8],
        "top_manufacturers": sorted(({"label": k, "count": v} for k, v in makers.items()), key=lambda x: -x["count"])[:8],
        "recent_activity": [{"action": a.action, "actor": n, "detail": a.detail, "created_at": a.created_at.isoformat()}
                            for a, n in activity],
        "readiness": {"issues": pv["issues"], "can_publish": pv["can_publish"]},
        "licence_valid_until": lic.valid_until.isoformat() if lic and lic.valid_until else None,
        "imports_last_30d": db.scalar(select(func.count()).select_from(StockImport).where(
            StockImport.tenant_id == ctx.tenant_id, StockImport.created_at >= now - timedelta(days=30))),
        "subscription": {"plan": sub.plan, "status": sub.status,
                         "current_period_end": sub.current_period_end.isoformat() if sub.current_period_end else None}
        if sub else None,
    }


@router.get("/me/activity")
def activity(limit: int = 100, offset: int = 0, ctx: TenantContext = Depends(require_owner), db: Session = Depends(get_db)):
    rows = db.execute(select(PlatformAuditLog, User.full_name).outerjoin(User, User.id == PlatformAuditLog.actor_user_id)
                      .where(PlatformAuditLog.tenant_id == ctx.tenant_id)
                      .order_by(PlatformAuditLog.created_at.desc()).offset(max(0, offset)).limit(max(1, min(limit, 200)))).all()
    return [{"action": a.action, "actor": n, "entity": a.entity, "detail": a.detail, "created_at": a.created_at.isoformat()}
            for a, n in rows]


# ------------------------------------------------------------------ team
def _team(db: Session, tenant_id) -> list[dict]:
    rows = db.execute(select(User, UserTenantRole.role).join(UserTenantRole, UserTenantRole.user_id == User.id)
                      .where(UserTenantRole.tenant_id == tenant_id).order_by(UserTenantRole.created_at)).all()
    ids = [u.id for u, _ in rows]
    last = dict(db.execute(select(AuthSession.user_id, func.max(AuthSession.last_used_at))
                           .where(AuthSession.user_id.in_(ids)).group_by(AuthSession.user_id)).all()) if ids else {}
    return [{"user_id": str(u.id), "full_name": u.full_name, "mobile": u.mobile, "role": r, "is_active": u.is_active,
             "last_seen_at": last[u.id].isoformat() if u.id in last else None} for u, r in rows]


@router.get("/me/team")
def team(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    return _team(db, ctx.tenant_id)


@router.post("/me/team", status_code=201)
def add_team_member(body: TeamMemberIn, request: Request, ctx: TenantContext = Depends(require_owner),
                    db: Session = Depends(get_db)):
    """Give another person access. Staff can edit stock but only owners can publish or change the profile."""
    u = db.scalars(select(User).where(User.mobile == body.mobile)).first()
    if u is None:
        if not body.password:
            raise HTTPException(422, detail={"code": "password_required",
                                             "message": "Set a starting password for this new user"})
        u = User(mobile=body.mobile, full_name=body.full_name, password_hash=hash_secret(body.password))
        db.add(u)
        db.flush()
    elif db.scalar(select(UserTenantRole.id).where(UserTenantRole.user_id == u.id, UserTenantRole.tenant_id == ctx.tenant_id)):
        raise HTTPException(409, detail={"code": "already_member", "message": "This person already has access"})
    db.add(UserTenantRole(user_id=u.id, tenant_id=ctx.tenant_id, role=body.role))
    audit(db, "team.added", actor=ctx.user, tenant_id=ctx.tenant_id, entity="user", entity_id=u.id,
          detail={"role": body.role, "mobile_last4": body.mobile[-4:]}, request=request)
    db.commit()
    return _team(db, ctx.tenant_id)


@router.delete("/me/team/{user_id}")
def remove_team_member(user_id: uuid.UUID, request: Request, ctx: TenantContext = Depends(require_owner),
                       db: Session = Depends(get_db)):
    if user_id == ctx.user.id:
        raise HTTPException(400, detail={"code": "self_remove", "message": "You cannot remove yourself"})
    r = db.scalars(select(UserTenantRole).where(UserTenantRole.user_id == user_id,
                                                UserTenantRole.tenant_id == ctx.tenant_id)).first()
    if r is None:
        raise HTTPException(404, detail={"code": "not_found", "message": "Not a member"})
    db.delete(r)
    audit(db, "team.removed", actor=ctx.user, tenant_id=ctx.tenant_id, entity="user", entity_id=user_id, request=request)
    db.commit()
    return _team(db, ctx.tenant_id)


@router.get("/me/compliance")
def compliance(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    """Checklist against the reported UP FSDA rules. A self-check aid, not a certificate."""
    from ..services.compliance import checklist
    return checklist(db, ctx.tenant)
