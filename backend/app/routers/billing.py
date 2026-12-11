"""Plans and payments for pharmacy owners, plus gateway webhooks."""
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import TenantContext, get_tenant_context, require_owner
from ..models import Payment
from ..services import payments, plans
from ..services.common import audit

router = APIRouter(prefix="/api/v1/billing", tags=["billing"])


class CheckoutIn(BaseModel):
    plan: str = Field(pattern="^(base|premium)$")


class ReferenceIn(BaseModel):
    reference: str = Field(min_length=6, max_length=60)
    note: str | None = Field(None, max_length=300)


@router.get("/plans")
def list_plans():
    return plans.public_plans()


@router.get("/me")
def my_billing(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    rows = db.scalars(select(Payment).where(Payment.tenant_id == ctx.tenant_id)
                      .order_by(Payment.created_at.desc()).limit(50)).all()
    nxt = plans.next_publish_at(db, ctx.tenant_id)
    return {
        **plans.plan_summary(db, ctx.tenant_id),
        "next_publish_allowed_at": nxt.isoformat() if nxt else None,
        "plans": plans.public_plans(),
        "payments": [payments.payment_out(p, include_checkout=p.status in ("created", "pending")) for p in rows],
        "provider": payments.get_provider().code,
    }


@router.post("/checkout", status_code=201)
def checkout(body: CheckoutIn, request: Request, ctx: TenantContext = Depends(require_owner),
             db: Session = Depends(get_db)):
    pay, _ = payments.create_payment(db, ctx.tenant, ctx.user.id, body.plan)
    audit(db, "billing.checkout", actor=ctx.user, tenant_id=ctx.tenant_id, entity="payment", entity_id=pay.id,
          detail={"plan": body.plan, "provider": pay.provider}, request=request)
    db.commit()
    return payments.payment_out(pay, include_checkout=True)


def _payment(db: Session, ctx: TenantContext, pid: uuid.UUID) -> Payment:
    p = db.scalars(select(Payment).where(Payment.id == pid, Payment.tenant_id == ctx.tenant_id)).first()
    if p is None:
        raise HTTPException(404, detail={"code": "not_found", "message": "Payment not found"})
    return p


@router.post("/payments/{pid}/reference")
def submit_reference(pid: uuid.UUID, body: ReferenceIn, request: Request, ctx: TenantContext = Depends(require_owner),
                     db: Session = Depends(get_db)):
    p = _payment(db, ctx, pid)
    payments.submit_reference(p, body.reference, body.note)
    audit(db, "billing.reference_submitted", actor=ctx.user, tenant_id=ctx.tenant_id, entity="payment",
          entity_id=p.id, request=request)
    db.commit()
    return payments.payment_out(p, include_checkout=True)


@router.post("/payments/{pid}/cancel")
def cancel(pid: uuid.UUID, ctx: TenantContext = Depends(require_owner), db: Session = Depends(get_db)):
    p = _payment(db, ctx, pid)
    if p.status not in ("created", "pending"):
        raise HTTPException(409, detail={"code": "payment_closed", "message": f"This payment is already {p.status}"})
    p.status = "cancelled"
    db.commit()
    return payments.payment_out(p)


@router.post("/webhook/{provider}", include_in_schema=False)
async def webhook(provider: str, request: Request, db: Session = Depends(get_db)):
    """Gateway callbacks. Each provider verifies its own signature in parse_webhook."""
    prov = payments.get_provider(provider)
    ev = prov.parse_webhook(dict(request.headers), await request.body())
    p = db.scalars(select(Payment).where(Payment.provider == prov.code,
                                         Payment.provider_order_id == ev.provider_order_id)).first()
    if p is None:
        return {"ok": True, "ignored": True}
    if ev.status == "paid":
        payments.mark_paid(db, p, provider_payment_id=ev.provider_payment_id, raw=ev.raw)
    elif ev.status == "failed" and p.status != "paid":
        payments.mark_failed(db, p, note="The payment gateway reported a failed payment.")
    db.commit()
    return {"ok": True}
