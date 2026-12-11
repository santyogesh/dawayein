"""Endpoints behind the fuller admin and owner dashboards."""
from tests.conftest import add_med, login, make_admin, onboard, publish


def _admin(client):
    login(client, "9876500190", "Admin")
    make_admin("9876500190")
    return login(client, "9876500190", "Admin")


def test_owner_insights_publication_export_and_activity(client):
    h, _ = onboard(client, "9876500101", "Insight Medicals")
    m = add_med(client, h, qty=2)
    client.put(f"/api/v1/inventory/{m['id']}/batches", headers=h,
               json={"batch_number": "B1", "expiry_date": "2020-01-01", "quantity": 2})
    assert publish(client, h).status_code == 201
    x = client.get("/api/v1/pharmacies/me/insights", headers=h).json()
    assert x["timeline"][-1]["published"] is True and x["streak_weeks"] == 1
    assert x["low_stock_count"] == 1 and x["expiring"][0]["expired"] is True
    assert x["readiness"]["can_publish"] is True and len(x["timeline"]) == 12
    pid = client.get("/api/v1/stock-publications/history", headers=h).json()["items"][0]["id"]
    d = client.get(f"/api/v1/stock-publications/{pid}", headers=h).json()
    assert d["version"] == 1 and len(d["items"]) == 1 and "purchase_price" not in d["items"][0]
    assert client.get(f"/api/v1/stock-publications/{pid}/export.csv", headers=h).text.startswith("name,strength")
    assert client.get("/api/v1/inventory/export.csv", headers=h).text.startswith("name,brand_name")
    acts = client.get("/api/v1/pharmacies/me/activity", headers=h).json()
    assert any(a["action"] == "tenant.created" for a in acts)
    # other tenants cannot read this publication
    h2, _ = onboard(client, "9876500102", "Other Medicals")
    assert client.get(f"/api/v1/stock-publications/{pid}", headers=h2).status_code == 404


def test_team_members(client):
    h, _ = onboard(client, "9876500111", "Team Medicals")
    r = client.post("/api/v1/pharmacies/me/team", headers=h, json={"mobile": "9876500112", "full_name": "Staff One"})
    assert r.status_code == 422  # new user needs a starting password
    r = client.post("/api/v1/pharmacies/me/team", headers=h,
                    json={"mobile": "9876500112", "full_name": "Staff One", "password": "staffpass1"})
    assert r.status_code == 201 and len(r.json()) == 2
    assert client.post("/api/v1/pharmacies/me/team", headers=h,
                       json={"mobile": "9876500112", "full_name": "Staff One"}).status_code == 409
    tok = client.post("/api/v1/auth/login-password", json={"mobile": "9876500112", "password": "staffpass1"}).json()
    hs = {"Authorization": f"Bearer {tok['access_token']}"}
    assert client.get("/api/v1/inventory", headers=hs).status_code == 200
    assert client.post("/api/v1/pharmacies/me/team", headers=hs,
                       json={"mobile": "9876500113", "full_name": "X", "password": "whatever1"}).status_code == 403
    staff_id = [m for m in r.json() if m["role"] == "staff"][0]["user_id"]
    assert len(client.delete(f"/api/v1/pharmacies/me/team/{staff_id}", headers=h).json()) == 1
    assert client.get("/api/v1/inventory", headers=hs).status_code == 403


def test_admin_analytics_users_feeds_announcements(client):
    h, _ = onboard(client, "9876500121", "Feed Medicals")
    add_med(client, h)
    publish(client, h)
    onboard(client, "9876500122", "Late Medicals")
    ha = _admin(client)
    a = client.get("/api/v1/admin/analytics", headers=ha).json()
    assert sum(w["count"] for w in a["registrations"]) == 2 and a["publications"][-1]["count"] == 1
    assert a["districts"][0]["district"] == "Aligarh" and a["districts"][0]["overdue"] == 1
    assert client.get("/api/v1/admin/publications", headers=ha).json()["total"] == 1
    assert client.get("/api/v1/admin/imports", headers=ha).status_code == 200
    users = client.get("/api/v1/admin/users", headers=ha, params={"role": "owner"}).json()
    assert users["total"] == 2 and users["items"][0]["pharmacies"]
    tid = client.get("/api/v1/admin/tenants", headers=ha, params={"q": "feed"}).json()["items"][0]["tenant_id"]
    det = client.get(f"/api/v1/admin/tenants/{tid}", headers=ha).json()
    assert det["stats"]["publications"] == 1 and det["team"][0]["role"] == "owner" and det["activity"]
    # announcements reach only the overdue pharmacy
    r = client.post("/api/v1/admin/announcements", headers=ha,
                    json={"title": "Publish your stock", "body": "Weekly update is due.", "only_overdue": True})
    assert r.json()["recipients"] == 1
    assert client.get("/api/v1/admin/announcements", headers=ha).json()[0]["recipients"] == 1
    assert client.get("/api/v1/pharmacies/me/notifications", headers=h).json() == []
    # deactivate a user, and admins cannot lock themselves out
    uid = [u for u in users["items"] if u["mobile"].endswith("0122")][0]["id"]
    assert client.patch(f"/api/v1/admin/users/{uid}", headers=ha, json={"is_active": False}).status_code == 200
    me = client.get("/api/v1/auth/me", headers=ha).json()["id"]
    assert client.patch(f"/api/v1/admin/users/{me}", headers=ha, json={"is_super_admin": False}).status_code == 400
    logs = client.get("/api/v1/admin/audit-logs", headers=ha, params={"action": "user."}).json()
    assert logs[0]["action"] == "user.updated"
    assert client.get("/api/v1/admin/analytics", headers=h).status_code == 403
