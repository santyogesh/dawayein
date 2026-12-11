"""Yearly plans and the features each one unlocks.

Prices live here (and are served to the frontends from GET /api/v1/public/plans), so the
dashboard, the pricing page and payment amounts always agree.

Billing is independent of regulatory verification: a pharmacy whose plan lapsed keeps its
public page and can still publish on the Base schedule. Premium extras switch off.
"""
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import StockPublication, Subscription

PLAN_YEAR_DAYS = 365

PLANS: dict[str, dict] = {
    "base": {
        "code": "base",
        "name": "Base",
        "price_inr": 1000,
        "period": "year",
        "tagline": "Everything the FSDA public page needs",
        "highlights": [
            "Public pharmacy page with licence and pharmacist details",
            "Counter QR code and printable poster",
            "Weekly stock update by CSV / Excel upload",
            "Reminders before your weekly update is due",
        ],
        "features": {
            "stock_update": "weekly",
            # Publications are limited to one per 144 h (6 days) so the 7-day FSDA cycle is always reachable.
            "min_publish_interval_hours": 144,
            "custom_theme": False,
        },
    },
    "premium": {
        "code": "premium",
        "name": "Premium",
        "price_inr": 3000,
        "period": "year",
        "tagline": "Daily stock and a choice of website designs",
        "highlights": [
            "Everything in Base",
            "Daily stock updates",
            "Choose from 10 website templates for your public page",
        ],
        "features": {
            "stock_update": "daily",
            "min_publish_interval_hours": 20,
            "custom_theme": True,
        },
    },
}

# A re-publish this soon after the first publication of a cycle counts as a correction,
# so an owner who spots a mistake can fix it at once on any plan.
CORRECTION_WINDOW = timedelta(hours=3)

FALLBACK_PLAN = "base"


def public_plans() -> list[dict]:
    return [{k: v for k, v in p.items()} for p in PLANS.values()]


def subscription(db: Session, tenant_id) -> Subscription | None:
    return db.scalars(select(Subscription).where(Subscription.tenant_id == tenant_id)).first()


def is_paid_and_current(sub: Subscription | None, today: date | None = None) -> bool:
    today = today or date.today()
    return bool(sub and sub.plan in PLANS and sub.status == "active" and sub.current_period_end
                and sub.current_period_end >= today)


def effective_plan_code(sub: Subscription | None, today: date | None = None) -> str:
    """Premium features only while a Premium year is paid and current; everyone else gets Base features."""
    if is_paid_and_current(sub, today):
        return sub.plan
    return FALLBACK_PLAN


def features(db: Session, tenant_id) -> dict:
    return PLANS[effective_plan_code(subscription(db, tenant_id))]["features"]


def plan_summary(db: Session, tenant_id) -> dict:
    sub = subscription(db, tenant_id)
    code = effective_plan_code(sub)
    today = date.today()
    if sub is None:
        state = "none"
    elif is_paid_and_current(sub, today):
        state = "active"
    elif sub.plan == "trial" or sub.status == "trialing":
        state = "trial"
    else:
        state = "expired"
    return {
        "subscribed_plan": sub.plan if sub else None,
        "status": sub.status if sub else None,
        "state": state,
        "current_period_end": sub.current_period_end.isoformat() if sub and sub.current_period_end else None,
        "days_left": (sub.current_period_end - today).days if sub and sub.current_period_end else None,
        "effective_plan": code,
        "features": PLANS[code]["features"],
    }


def _now() -> datetime:
    return datetime.now(timezone.utc)


def next_publish_at(db: Session, tenant_id, now: datetime | None = None) -> datetime | None:
    """When the plan allows the next publication, or None if it is allowed now."""
    now = now or _now()
    interval = timedelta(hours=features(db, tenant_id)["min_publish_interval_hours"])
    first_in_window = db.scalars(
        select(StockPublication.published_at)
        .where(StockPublication.tenant_id == tenant_id, StockPublication.published_at > now - interval)
        .order_by(StockPublication.published_at).limit(1)).first()
    if first_in_window is None:
        return None
    if first_in_window.tzinfo is None:
        first_in_window = first_in_window.replace(tzinfo=timezone.utc)
    if now - first_in_window <= CORRECTION_WINDOW:
        return None
    return first_in_window + interval


def activate(sub: Subscription, plan: str, paid_on: date) -> tuple[date, date]:
    """Start or extend a yearly plan. Renewing the same plan early adds a year to the current end."""
    if sub.plan == plan and sub.current_period_end and sub.current_period_end >= paid_on and sub.status == "active":
        start = sub.current_period_end + timedelta(days=1)
    else:
        start = paid_on
    end = start + timedelta(days=PLAN_YEAR_DAYS - 1)
    sub.plan, sub.status, sub.payment_status, sub.current_period_end = plan, "active", "paid", end
    return start, end
