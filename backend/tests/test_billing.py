from datetime import date, datetime, timedelta, timezone

import pytest

from app.db import SessionLocal
from app.models import Subscription
from app.services import plans
from tests.conftest import add_med, login, make_admin, onboard, publish


@pytest.fixture
def clock(monkeypatch):
    """Publications are immutable, so move the plan's clock forward instead of moving them back."""
    state = {"offset": timedelta()}
    monkeypatch.setattr(plans, "_now", lambda: datetime.now(timezone.utc) + state["offset"])

    def advance(hours: int):
        state["offset"] += timedelta(hours=hours)
    return advance


def test_public_prices_hidden_by_default_and_switchable(client):
    h, slug = onboard(client, "9876501001", "Price Pharmacy")
    add_med(client, h)
    assert publish(client, h).status_code == 201
    stock = client.get(f"/api/v1/public/pharmacies/{slug}/stock").json()
    assert stock["show_prices"] is False and stock["items"][0]["mrp"] is None
    assert client.get(f"/api/v1/public/pharmacies/{slug}").json()["prices_shown"] == []

    ha = login(client, "9876501999", "Admin")
    make_admin("9876501999")
    assert client.get("/api/v1/admin/settings", headers=ha).json() == {"public_show_prices": False}
    assert client.patch("/api/v1/admin/settings", headers=ha, json={"public_show_prices": "yes"}).status_code == 422
    assert client.patch("/api/v1/admin/settings", headers=h, json={"public_show_prices": True}).status_code == 403
    r = client.patch("/api/v1/admin/settings", headers=ha, json={"public_show_prices": True})
    assert r.status_code == 200 and r.json()["public_show_prices"] is True
    # prices are only snapshotted while the switch is on, so they appear from the next publication
    assert publish(client, h).status_code == 201
    assert client.get(f"/api/v1/public/pharmacies/{slug}/stock").json()["items"][0]["mrp"] == "33.60"


def test_base_plan_limits_publishing_to_weekly_with_correction_window(client, clock):
    h, _ = onboard(client, "9876501002", "Weekly Pharmacy")
    add_med(client, h)
    assert publish(client, h).status_code == 201
    add_med(client, h, "Crocin")
    assert publish(client, h).status_code == 201  # correction right after publishing
    clock(4)  # outside the 3 h correction window
    r = publish(client, h)
    assert r.status_code == 429 and r.json()["error"]["code"] == "plan_publish_limit"
    pv = client.post("/api/v1/stock-publications/preview", headers=h).json()
    assert pv["can_publish"] is False and pv["next_publish_allowed_at"]
    clock(24 * 6 - 4)
    assert publish(client, h).status_code == 201


def test_manual_payment_activates_premium_and_unlocks_daily_and_theme(client, clock):
    h, slug = onboard(client, "9876501003", "Premium Pharmacy")
    ha = login(client, "9876501998", "Admin")
    make_admin("9876501998")
    me = client.get("/api/v1/billing/me", headers=h).json()
    assert me["effective_plan"] == "base" and me["state"] == "trial"
    assert [p["price_inr"] for p in client.get("/api/v1/public/plans").json()] == [1000, 3000]

    # theme needs premium
    theme = {"template": "lavender"}
    assert client.put("/api/v1/pharmacies/me/theme", headers=h, json=theme).status_code == 402
    assert client.put("/api/v1/pharmacies/me/theme", headers=h, json={"template": "classic"}).status_code == 200
    assert client.put("/api/v1/pharmacies/me/theme", headers=h, json={"template": "nope"}).status_code == 422

    pay = client.post("/api/v1/billing/checkout", headers=h, json={"plan": "premium"}).json()
    assert pay["amount_inr"] == 3000 and pay["status"] == "created" and pay["checkout"]["kind"] == "manual"
    r = client.post(f"/api/v1/billing/payments/{pay['id']}/reference", headers=h, json={"reference": "UTR123456789"})
    assert r.json()["status"] == "pending"
    # a second checkout while one is pending is refused
    assert client.post("/api/v1/billing/checkout", headers=h, json={"plan": "base"}).status_code == 409
    queue = client.get("/api/v1/admin/payments?status=pending", headers=ha).json()
    assert queue["awaiting_review"] == 1 and queue["items"][0]["reference"] == "UTR123456789"
    assert client.post(f"/api/v1/admin/payments/{pay['id']}/mark-paid", headers=ha, json={}).json()["status"] == "paid"
    # idempotent
    assert client.post(f"/api/v1/admin/payments/{pay['id']}/mark-paid", headers=ha, json={}).status_code == 200

    me = client.get("/api/v1/billing/me", headers=h).json()
    assert me["effective_plan"] == "premium" and me["state"] == "active"
    assert me["current_period_end"] == (date.today() + timedelta(days=364)).isoformat()
    assert client.put("/api/v1/pharmacies/me/theme", headers=h, json=theme).status_code == 200
    assert client.get(f"/api/v1/public/pharmacies/{slug}").json()["theme"] == {"template": "lavender"}
    assert client.get("/api/v1/pharmacies/me", headers=h).json()["site_template"] == "lavender"
    page = client.get(f"/{slug}").text
    assert "--g:#7c3aed" in page and "Drug licence" in page

    add_med(client, h)
    assert publish(client, h).status_code == 201
    clock(21)
    assert publish(client, h).status_code == 201  # daily on premium

    # plan lapses -> theme no longer shown, base limits again
    with SessionLocal() as db:
        db.query(Subscription).one().current_period_end = date.today() - timedelta(days=1)
        db.commit()
    assert client.get(f"/api/v1/public/pharmacies/{slug}").json()["theme"] == {"template": "classic"}
    assert "#7c3aed" not in client.get(f"/{slug}").text
    assert client.get("/api/v1/billing/me", headers=h).json()["state"] == "expired"


def test_renewal_extends_and_reject_flow(client):
    h, _ = onboard(client, "9876501004", "Renew Pharmacy")
    ha = login(client, "9876501997", "Admin")
    make_admin("9876501997")
    p1 = client.post("/api/v1/billing/checkout", headers=h, json={"plan": "base"}).json()
    client.post(f"/api/v1/admin/payments/{p1['id']}/mark-paid", headers=ha, json={"reference": "BANK1"})
    p2 = client.post("/api/v1/billing/checkout", headers=h, json={"plan": "base"}).json()
    r = client.post(f"/api/v1/admin/payments/{p2['id']}/reject", headers=ha, json={"note": "UTR not found"})
    assert r.json()["status"] == "failed"
    p3 = client.post("/api/v1/billing/checkout", headers=h, json={"plan": "base"}).json()
    paid = client.post(f"/api/v1/admin/payments/{p3['id']}/mark-paid", headers=ha, json={}).json()
    assert paid["period_end"] == (date.today() + timedelta(days=365 * 2 - 1)).isoformat()
    # other tenants cannot touch this payment
    h2, _ = onboard(client, "9876501005", "Other")
    assert client.post(f"/api/v1/billing/payments/{p3['id']}/cancel", headers=h2).status_code == 404
    revenue = client.get("/api/v1/admin/payments", headers=ha).json()["revenue"]
    assert revenue["base"] == {"count": 2, "amount_inr": 2000}


def test_effective_plan_rules():
    s = Subscription(plan="premium", status="active", current_period_end=date(2027, 1, 1))
    assert plans.effective_plan_code(s, date(2026, 12, 31)) == "premium"
    assert plans.effective_plan_code(s, date(2027, 1, 2)) == "base"
    assert plans.effective_plan_code(Subscription(plan="trial", status="trialing")) == "base"
