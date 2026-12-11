"""Public, unauthenticated API. Reads ONLY published snapshots and approved profile fields.

Never touches operational_inventory, medicine_batches, purchase prices or suppliers.
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..freshness import freshness
from ..models import (DocumentStorage, Pharmacist, Pharmacy, PharmacyLicence, PublishedInventory, StockPublication,
                      Tenant)
from ..regulatory import current_config, merged_with_defaults, public_price_fields
from .. import site_templates
from ..services import plans
from ..services.publishing import latest_publication
from ..services.qr import pharmacy_url
from ..services.storage import get_storage

router = APIRouter(prefix="/api/v1/public", tags=["public"])


def _tenant(db: Session, slug: str) -> Tenant:
    t = db.scalars(select(Tenant).where(Tenant.slug == slug.lower(), Tenant.status == "active",
                                        Tenant.deleted_at.is_(None))).first()
    if t is None:
        raise HTTPException(404, detail={"code": "not_found", "message": "Pharmacy not found"})
    return t


def _img(doc_id) -> str | None:
    return f"/api/v1/public/images/{doc_id}" if doc_id else None


@router.get("/regulatory-config")
def regulatory_config(db: Session = Depends(get_db)):
    row = current_config(db)
    return {"version": row.version, "config": row.config}


@router.get("/plans")
def public_plans():
    """Plan names, prices and features for the pricing page."""
    return plans.public_plans()


@router.get("/site-templates")
def site_template_list():
    """The website templates a Premium pharmacy can pick from (classic is the default for everyone)."""
    return site_templates.catalogue()


@router.get("/pharmacies/{slug}")
def pharmacy(slug: str, response: Response, db: Session = Depends(get_db)):
    t = _tenant(db, slug)
    ph = db.scalars(select(Pharmacy).where(Pharmacy.tenant_id == t.id)).one()
    lic = db.scalars(select(PharmacyLicence).where(PharmacyLicence.tenant_id == t.id,
                                                   PharmacyLicence.deleted_at.is_(None))).first()
    pharmacists = db.scalars(select(Pharmacist).where(Pharmacist.tenant_id == t.id, Pharmacist.deleted_at.is_(None))
                             .order_by(Pharmacist.is_primary.desc())).all()
    cfg = merged_with_defaults(current_config(db).config)
    pub = latest_publication(db, t.id)
    licences = db.scalars(select(PharmacyLicence).where(PharmacyLicence.tenant_id == t.id,
                                                        PharmacyLicence.deleted_at.is_(None))
                          .order_by(PharmacyLicence.created_at)).all()
    tpl = site_templates.chosen_id(ph.theme, plans.features(db, t.id)["custom_theme"])
    response.headers["Cache-Control"] = "public, max-age=60, stale-while-revalidate=300"
    return {
        "slug": t.slug, "url": pharmacy_url(t.slug), "is_demo": ph.is_demo, "category": t.category,
        "name": ph.name, "licence_holder_name": ph.licence_holder_name,
        "licence_holder_address": ph.licence_holder_address or ph.address_line,
        "address": {"line": ph.address_line, "locality": ph.locality, "district": ph.district, "state": ph.state,
                    "pincode": ph.pincode},
        "geo": {"lat": float(ph.latitude), "lng": float(ph.longitude)} if ph.latitude is not None else None,
        "phone": ph.phone, "whatsapp": ph.whatsapp, "business_hours": ph.business_hours, "gstin": ph.gstin,
        "logo_url": _img(ph.logo_document_id), "profile_verification": ph.profile_verification,
        "licence": {"number": lic.licence_number, "form": lic.licence_form, "issuing_authority": lic.issuing_authority,
                    "valid_until": lic.valid_until.isoformat() if lic.valid_until else None,
                    "verification_status": lic.verification_status} if lic else None,
        "licences": [{"number": x.licence_number, "form": x.licence_form, "issuing_authority": x.issuing_authority,
                      "valid_until": x.valid_until.isoformat() if x.valid_until else None,
                      "verification_status": x.verification_status} for x in licences],
        "pharmacists": [{"name": p.full_name, "registration_number": p.registration_number,
                         "pharmacy_council": p.pharmacy_council, "qualification": p.qualification,
                         "photo_url": _img(p.photo_document_id), "is_primary": p.is_primary,
                         "registration_valid_until": (p.registration_valid_until.isoformat()
                                                      if p.registration_valid_until else None),
                         # only "verified" when a platform admin independently verified it
                         "verification_status": p.verification_status} for p in pharmacists],
        "stock": {"last_published_at": pub.published_at.isoformat() if pub else None,
                  "version": pub.version if pub else None,
                  "item_count": pub.item_count if pub else 0,
                  "available_count": pub.available_count if pub else 0,
                  "freshness": freshness(pub.published_at if pub else None, cfg)},
        "prices_shown": sorted(public_price_fields(cfg, t.category)),
        "regulatory_source": cfg["source"],
        "pages": {"disclosure": pharmacy_url(t.slug), "stock": pharmacy_url(t.slug) + "/stock"},
        "theme": {"template": tpl},
        "disclaimer": "Information is provided by the pharmacy. Listing on Dawayein does not certify regulatory "
                      "compliance. Availability is as of the last published date; please call to confirm.",
    }


@router.get("/pharmacies/{slug}/stock")
def stock(slug: str, response: Response, q: str | None = None, manufacturer: str | None = None,
          availability: str | None = Query(None, pattern="^(available|low_stock|out_of_stock|in_stock)$"),
          page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200), db: Session = Depends(get_db)):
    t = _tenant(db, slug)
    pf = public_price_fields(merged_with_defaults(current_config(db).config), t.category)
    pub = latest_publication(db, t.id)
    if pub is None:
        return {"publication": None, "items": [], "total": 0, "page": page, "page_size": page_size,
                "manufacturers": []}
    base = select(PublishedInventory).where(PublishedInventory.publication_id == pub.id)
    if q:
        like = f"%{q.lower()}%"
        base = base.where(or_(func.lower(PublishedInventory.name).like(like),
                              func.lower(PublishedInventory.brand_name).like(like),
                              func.lower(PublishedInventory.generic_name).like(like),
                              func.lower(PublishedInventory.composition).like(like)))
    if manufacturer:
        base = base.where(PublishedInventory.manufacturer == manufacturer)
    if availability == "in_stock":
        base = base.where(PublishedInventory.availability != "out_of_stock")
    elif availability:
        base = base.where(PublishedInventory.availability == availability)
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    rows = db.scalars(base.order_by(PublishedInventory.name).offset((page - 1) * page_size).limit(page_size)).all()
    mfrs = db.scalars(select(PublishedInventory.manufacturer).where(PublishedInventory.publication_id == pub.id,
                                                                    PublishedInventory.manufacturer.is_not(None))
                      .distinct().order_by(PublishedInventory.manufacturer)).all()
    response.headers["Cache-Control"] = "public, max-age=60, stale-while-revalidate=300"
    return {
        "show_prices": bool(pf),
        "publication": {"version": pub.version, "published_at": pub.published_at.isoformat(),
                        "item_count": pub.item_count},
        "items": [{"name": r.name, "brand_name": r.brand_name, "generic_name": r.generic_name,
                   "composition": r.composition, "strength": r.strength, "dosage_form": r.dosage_form,
                   "pack_size": r.pack_size, "manufacturer": r.manufacturer, "availability": r.availability,
                   # Prices are filtered again at read time so switching public prices off hides old snapshots too.
                   "mrp": str(r.mrp) if r.mrp is not None and "mrp" in pf else None,
                   "ptc": (str(r.selling_price if r.selling_price is not None else r.mrp)
                           if (r.selling_price is not None or r.mrp is not None) and pf & {"ptc", "mrp"} else None),
                   "ptr": str(r.ptr) if r.ptr is not None and "ptr" in pf else None,
                   "published_at": pub.published_at.isoformat()} for r in rows],
        "total": total, "page": page, "page_size": page_size, "manufacturers": mfrs,
    }


@router.get("/images/{doc_id}")
def image(doc_id: uuid.UUID, db: Session = Depends(get_db)):
    doc = db.get(DocumentStorage, doc_id)
    if doc is None or not doc.is_public or doc.deleted_at is not None or not doc.content_type.startswith("image/"):
        raise HTTPException(404, detail={"code": "not_found", "message": "Not found"})
    return Response(get_storage().get(doc.storage_key), media_type=doc.content_type,
                    headers={"Cache-Control": "public, max-age=86400"})
