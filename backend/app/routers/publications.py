from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import TenantContext, require_owner, get_tenant_context
from ..models import StockPublication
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
