import csv
import io
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import TenantContext, require_owner, get_tenant_context
from ..models import PublishedInventory, StockPublication
from ..schemas import Page, PublicationOut, PublishIn
from ..services import publishing

router = APIRouter(prefix="/api/v1/stock-publications", tags=["publishing"])


@router.post("/preview")
def preview(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    return publishing.preview(db, ctx.tenant, ctx.user)


@router.post("", status_code=201)
def publish(body: PublishIn, request: Request, ctx: TenantContext = Depends(require_owner),
            db: Session = Depends(get_db)):
    """Owner-only, explicit confirmation required. Idempotent on idempotency_key."""
    pub, created = publishing.publish(
        db, ctx.tenant, ctx.user, idempotency_key=body.idempotency_key, confirmation=body.confirmation_text,
        expected_hash=body.expected_content_hash, platform=body.client_platform,
        ip=request.client.host if request.client else None)
    return {"created": created, "publication": PublicationOut.model_validate(pub)}


@router.get("/history", response_model=Page[PublicationOut])
def history(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
            ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    base = select(StockPublication).where(StockPublication.tenant_id == ctx.tenant_id)
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    rows = db.scalars(base.order_by(StockPublication.version.desc()).offset((page - 1) * page_size)
                      .limit(page_size)).all()
    return Page(items=[PublicationOut.model_validate(r) for r in rows], total=total, page=page, page_size=page_size)


def _pub(db: Session, tenant_id, pub_id: uuid.UUID) -> StockPublication:
    p = db.scalars(select(StockPublication).where(StockPublication.id == pub_id,
                                                  StockPublication.tenant_id == tenant_id)).first()
    if p is None:
        raise HTTPException(404, detail={"code": "not_found", "message": "Publication not found"})
    return p


PUB_COLS = ("name", "strength", "dosage_form", "pack_size", "manufacturer", "composition", "availability", "mrp")


@router.get("/{pub_id}")
def publication_detail(pub_id: uuid.UUID, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    """The exact list that went public in this version (immutable)."""
    p = _pub(db, ctx.tenant_id, pub_id)
    items = db.scalars(select(PublishedInventory).where(PublishedInventory.publication_id == p.id)
                       .order_by(PublishedInventory.name)).all()
    return {**PublicationOut.model_validate(p).model_dump(mode="json"), "owner_confirmation": p.owner_confirmation,
            "regulatory_config_version": p.regulatory_config_version,
            "items": [{c: (str(getattr(i, c)) if c == "mrp" and i.mrp is not None else getattr(i, c)) for c in PUB_COLS}
                      for i in items]}


@router.get("/{pub_id}/export.csv")
def publication_csv(pub_id: uuid.UUID, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    p = _pub(db, ctx.tenant_id, pub_id)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(PUB_COLS)
    for i in db.scalars(select(PublishedInventory).where(PublishedInventory.publication_id == p.id)
                        .order_by(PublishedInventory.name)):
        w.writerow([getattr(i, c) for c in PUB_COLS])
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="stock-v{p.version}.csv"'})
