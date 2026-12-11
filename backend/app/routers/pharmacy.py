import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import Principal, TenantContext, get_principal, get_tenant_context, require_owner
from ..freshness import freshness
from ..models import (DocumentStorage, Medicine, Notification, NotificationPreference, OperationalInventory,
                      Pharmacist, Pharmacy, PharmacyLicence, Subscription, Tenant, UserTenantRole)
from ..regulatory import current_config
from ..schemas import (RESERVED_SLUGS, SENSITIVE_PROFILE_FIELDS, LicenceIn, LicenceOut, PharmacistIn, PharmacistOut, PharmacyCreate,
                       PharmacyUpdate)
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


# ------------------------------------------------------------------ public page theme (Premium)
class ThemeIn(BaseModel):
    primary: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    accent: str | None = Field(None, pattern=r"^#[0-9a-fA-F]{6}$")
    header_style: str = Field("solid", pattern="^(solid|gradient)$")
    banner_text: str | None = Field(None, max_length=140)


@router.put("/me/theme")
def put_theme(request: Request, body: ThemeIn | None = None, ctx: TenantContext = Depends(require_owner),
              db: Session = Depends(get_db)):
    """Set (or clear, with a null body) the public page theme. Needs a current Premium plan."""
    if body is not None and not plans.features(db, ctx.tenant_id)["custom_theme"]:
        raise HTTPException(402, detail={"code": "plan_required",
                                         "message": "Custom themes are part of the Premium plan."})
    ph = _pharmacy(db, ctx.tenant_id)
    ph.theme = body.model_dump() if body else None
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


@router.get("/me/compliance")
def compliance(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    """Checklist against the reported UP FSDA rules. A self-check aid, not a certificate."""
    from ..services.compliance import checklist
    return checklist(db, ctx.tenant)
