"""Payments, behind a small provider interface so a real gateway can be plugged in later.

Today only the "manual" provider exists: the owner pays by UPI / bank transfer, types the UTR
(transaction reference) in the dashboard, and a platform admin marks the payment as paid.

Adding a gateway (Razorpay, Cashfree, PhonePe, ...):
  1. Subclass PaymentProvider in this file (or a new module) and implement
     `start_checkout` (create the gateway order, return what the browser/app needs to open
     checkout) and `parse_webhook` (verify the signature, return a WebhookEvent).
  2. Register it in PROVIDERS and set DAWAYEIN_PAYMENT_PROVIDER=<code> plus its keys.
  3. Point the gateway's webhook at POST /api/v1/billing/webhook/<code>.
Everything else (plan prices, activating the year, audit, the UI) stays the same, because
both the admin "mark paid" action and webhooks finish through `mark_paid`.
"""
from dataclasses import dataclass
from datetime import date, datetime, timezone
from urllib.parse import quote, urlencode

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Payment, Pharmacy, Subscription, Tenant
from . import plans
from .notify import notify


@dataclass
class WebhookEvent:
    provider_order_id: str
    status: str  # paid | failed
    provider_payment_id: str | None = None
    raw: dict | None = None


class PaymentProvider:
    code = "base"
    # True when the gateway confirms payment itself (webhook); False when an admin must confirm.
    auto_confirms = False

    def start_checkout(self, payment: Payment, tenant: Tenant, pharmacy: Pharmacy) -> dict:
        raise NotImplementedError

    def parse_webhook(self, headers: dict, body: bytes) -> WebhookEvent:
        raise HTTPException(404, detail={"code": "no_webhook", "message": "This provider has no webhook"})


class ManualProvider(PaymentProvider):
    """UPI / bank transfer. The owner submits the UTR; an admin verifies it against the bank statement."""

    code = "manual"

    def start_checkout(self, payment: Payment, tenant: Tenant, pharmacy: Pharmacy) -> dict:
        s = get_settings()
        amount = f"{payment.amount_paise / 100:.2f}"
        note = f"Dawayein {payment.plan} {tenant.slug}"[:50]
        upi_link = None
        if s.manual_upi_id:
            upi_link = "upi://pay?" + urlencode({"pa": s.manual_upi_id, "pn": s.manual_payee_name, "am": amount,
                                                 "cu": "INR", "tn": note}, quote_via=quote)
        return {
            "kind": "manual",
            "amount_inr": amount,
            "upi_id": s.manual_upi_id or None,
            "payee_name": s.manual_payee_name,
            "upi_link": upi_link,
            "bank_details": s.manual_bank_details or None,
            "reference_note": note,
            "instructions": ("Pay the exact amount by UPI or bank transfer, then enter the UTR / transaction "
                             "reference below. Your plan starts as soon as the Dawayein team confirms the payment "
                             "(usually within one working day)."),
        }


PROVIDERS: dict[str, PaymentProvider] = {p.code: p for p in (ManualProvider(),)}


def get_provider(code: str | None = None) -> PaymentProvider:
    code = code or get_settings().payment_provider
    if code not in PROVIDERS:
        raise HTTPException(503, detail={"code": "payment_provider_unavailable",
                                         "message": f"Payment provider '{code}' is not set up"})
    return PROVIDERS[code]


def _err(status: int, code: str, msg: str) -> HTTPException:
    return HTTPException(status, detail={"code": code, "message": msg})


def create_payment(db: Session, tenant: Tenant, user_id, plan: str) -> tuple[Payment, dict]:
    if plan not in plans.PLANS:
        raise _err(400, "unknown_plan", "Choose Base or Premium")
    provider = get_provider()
    # One open attempt per tenant: reuse it if it is for the same plan, otherwise cancel it.
    for open_p in db.scalars(select(Payment).where(Payment.tenant_id == tenant.id,
                                                   Payment.status.in_(("created", "pending")))):
        if open_p.status == "pending":
            raise _err(409, "payment_pending",
                       "A payment is already waiting for confirmation. Cancel it first to choose another plan.")
        open_p.status = "cancelled"
    pay = Payment(tenant_id=tenant.id, plan=plan, amount_paise=plans.PLANS[plan]["price_inr"] * 100,
                  provider=provider.code, created_by=user_id, status="created", raw={})
    db.add(pay)
    db.flush()
    pay.provider_order_id = pay.provider_order_id or f"dw_{pay.id.hex[:20]}"
    ph = db.scalars(select(Pharmacy).where(Pharmacy.tenant_id == tenant.id)).one()
    checkout = provider.start_checkout(pay, tenant, ph)
    pay.raw = {**(pay.raw or {}), "checkout": checkout}
    return pay, checkout


def submit_reference(pay: Payment, reference: str, note: str | None) -> None:
    if pay.status not in ("created", "pending"):
        raise _err(409, "payment_closed", f"This payment is already {pay.status}")
    if get_provider(pay.provider).auto_confirms:
        raise _err(400, "not_manual", "This payment is confirmed by the gateway")
    pay.provider_payment_id = reference.strip()
    pay.payer_note = note
    pay.status = "pending"


def mark_paid(db: Session, pay: Payment, *, provider_payment_id: str | None = None, reviewer_id=None,
              note: str | None = None, raw: dict | None = None) -> Payment:
    """Idempotent. Activates (or extends) the tenant's yearly plan."""
    if pay.status == "paid":
        return pay
    if pay.status in ("cancelled", "failed") and reviewer_id is None:
        raise _err(409, "payment_closed", f"This payment is already {pay.status}")
    sub = db.scalars(select(Subscription).where(Subscription.tenant_id == pay.tenant_id)).first()
    if sub is None:
        sub = Subscription(tenant_id=pay.tenant_id, feature_limits={"max_medicines": 5000})
        db.add(sub)
    now = datetime.now(timezone.utc)
    pay.period_start, pay.period_end = plans.activate(sub, pay.plan, date.today())
    pay.status, pay.paid_at = "paid", now
    pay.provider_payment_id = provider_payment_id or pay.provider_payment_id
    pay.reviewed_by = reviewer_id
    if note:
        pay.admin_note = note
    if raw:
        pay.raw = {**(pay.raw or {}), "confirmation": raw}
    name = plans.PLANS[pay.plan]["name"]
    notify(db, pay.tenant_id, "billing", f"{name} plan active",
           f"Thank you. Your {name} plan is active until {pay.period_end:%d %b %Y}.", f"paid:{pay.id}")
    return pay


def mark_failed(db: Session, pay: Payment, *, reviewer_id=None, note: str | None = None) -> Payment:
    if pay.status == "paid":
        raise _err(409, "payment_paid", "This payment is already confirmed")
    pay.status, pay.reviewed_by, pay.admin_note = "failed", reviewer_id, note
    notify(db, pay.tenant_id, "billing", "Payment not confirmed",
           note or "We could not match your payment. Please check the reference and try again.", f"failed:{pay.id}")
    return pay


def payment_out(p: Payment, include_checkout: bool = False) -> dict:
    out = {"id": str(p.id), "plan": p.plan, "amount_inr": p.amount_paise / 100, "status": p.status,
           "provider": p.provider, "reference": p.provider_payment_id, "payer_note": p.payer_note,
           "admin_note": p.admin_note, "created_at": p.created_at.isoformat(),
           "paid_at": p.paid_at.isoformat() if p.paid_at else None,
           "period_start": p.period_start.isoformat() if p.period_start else None,
           "period_end": p.period_end.isoformat() if p.period_end else None}
    if include_checkout:
        out["checkout"] = (p.raw or {}).get("checkout")
    return out
