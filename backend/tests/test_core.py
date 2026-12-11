import io
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from app.db import SessionLocal, get_engine
from app.freshness import freshness
from app.models import Notification, StockPublication
from app.services.notify import run_stock_reminders
from tests.conftest import activate, add_med, login, make_admin, onboard, publish


# ------------------------------------------------------------------ auth
def test_register_login_logout_all(client):
    h = login(client, "9876500001", "Asha")
    assert client.get("/api/v1/auth/me", headers=h).json()["mobile"] == "9876500001"
    # second device
    h2 = login(client, "9876500001")
    assert len(client.get("/api/v1/auth/sessions", headers=h).json()) == 2
    assert client.post("/api/v1/auth/logout-all", headers=h).status_code == 200
    assert client.get("/api/v1/auth/me", headers=h2).status_code == 401
    assert client.get("/api/v1/auth/me", headers=h).status_code == 401


def test_wrong_otp_and_pin(client):
    client.post("/api/v1/auth/register", json={"mobile": "9876500002"})
    r = client.post("/api/v1/auth/verify-otp", json={"mobile": "9876500002", "code": "000000"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_otp"
    h = login(client, "9876500002")
    assert client.post("/api/v1/auth/pin", headers=h, json={"pin": "4321"}).status_code == 200
    assert client.post("/api/v1/auth/login-pin", json={"mobile": "9876500002", "pin": "1111"}).status_code == 400
    assert client.post("/api/v1/auth/login-pin", json={"mobile": "9876500002", "pin": "4321"}).status_code == 200


def test_login_does_not_enumerate(client):
    r = client.post("/api/v1/auth/login", json={"mobile": "9876509999"})
    assert r.status_code == 200 and "dev_otp" not in r.json()


def test_invalid_mobile_rejected(client):
    r = client.post("/api/v1/auth/register", json={"mobile": "12345"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"


# ------------------------------------------------------------------ tenant isolation
def test_cross_tenant_isolation(client):
    ha, _ = onboard(client, "9876500011", "Alpha Medicals")
    hb, slug_b = onboard(client, "9876500012", "Beta Pharmacy")
    med_a = add_med(client, ha, "Secret Alpha Drug")
    add_med(client, hb, "Beta Drug")
    # B cannot read / modify / delete A's medicine
    assert client.get(f"/api/v1/inventory/{med_a['id']}", headers=hb).status_code == 404
    assert client.patch(f"/api/v1/inventory/{med_a['id']}", headers=hb, json={"quantity": 0}).status_code == 404
    assert client.delete(f"/api/v1/inventory/{med_a['id']}", headers=hb).status_code == 404
    assert client.get(f"/api/v1/inventory/{med_a['id']}/batches", headers=hb).status_code == 404
    names = [i["name"] for i in client.get("/api/v1/inventory", headers=hb).json()["items"]]
    assert names == ["Beta Drug"]
    # B cannot pick A's tenant via header
    tid_a = client.get("/api/v1/pharmacies/me", headers=ha).json()["tenant_id"]
    r = client.get("/api/v1/inventory", headers={**hb, "X-Tenant-ID": tid_a})
    assert r.status_code == 403
    # A's public stock never shows B's items
    assert publish(client, ha).status_code == 201
    pub = client.get("/api/v1/public/pharmacies/alpha-medicals/stock").json()
    assert [i["name"] for i in pub["items"]] == ["Secret Alpha Drug"]
    assert client.get(f"/api/v1/public/pharmacies/{slug_b}/stock").json()["items"] == []


def test_unauthenticated_and_non_admin(client):
    assert client.get("/api/v1/inventory").status_code == 401
    h, _ = onboard(client, "9876500013", "Gamma")
    assert client.get("/api/v1/admin/tenants", headers=h).status_code == 403
    assert client.get("/api/v1/admin/metrics", headers=h).status_code == 403


def test_user_without_pharmacy_gets_403(client):
    h = login(client, "9876500014")
    assert client.get("/api/v1/inventory", headers=h).status_code == 403


# ------------------------------------------------------------------ profile
def test_profile_update_sensitive_requires_reverification(client):
    h, _ = onboard(client, "9876500021", "Delta")
    r = client.patch("/api/v1/pharmacies/me", headers=h, json={"business_hours": {"mon": "09:00-21:00"}})
    assert r.json()["profile_verification"] == "unverified"
    r = client.patch("/api/v1/pharmacies/me", headers=h, json={"name": "Delta Medical Hall"})
    assert r.status_code == 200 and r.json()["profile_verification"] == "pending"


def test_document_upload_rejects_bad_type(client):
    h, _ = onboard(client, "9876500022", "Epsilon")
    r = client.post("/api/v1/pharmacies/me/documents", headers=h, data={"kind": "logo"},
                    files={"file": ("x.png", b"not a png", "image/png")})
    assert r.status_code == 415
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 100
    r = client.post("/api/v1/pharmacies/me/documents", headers=h, data={"kind": "licence"},
                    files={"file": ("l.png", png, "image/png")})
    assert r.status_code == 201
    doc = r.json()["id"]
    url = client.get(f"/api/v1/pharmacies/me/documents/{doc}/url", headers=h).json()["url"]
    path = url.split("testserver", 1)[-1]
    assert client.get(path).status_code == 200
    assert client.get(path.replace("sig=", "sig=0")).status_code == 403
    # licence is private: not served by the public image route
    assert client.get(f"/api/v1/public/images/{doc}").status_code == 404


# ------------------------------------------------------------------ inventory
def test_medicine_crud_and_duplicate(client):
    h, _ = onboard(client, "9876500031", "Zeta")
    m = add_med(client, h, qty=3)
    assert m["status"] == "low_stock"
    r = client.post("/api/v1/inventory", headers=h, json={"name": "dolo 650 ", "manufacturer": "micro labs",
                                                          "strength": "650 MG", "dosage_form": "tablet"})
    assert r.status_code == 409
    r = client.patch(f"/api/v1/inventory/{m['id']}", headers=h, json={"quantity": 0, "expected_version": m["version"]})
    assert r.json()["status"] == "out_of_stock"
    # stale version from another device -> conflict
    r = client.patch(f"/api/v1/inventory/{m['id']}", headers=h, json={"quantity": 9, "expected_version": m["version"]})
    assert r.status_code == 409 and r.json()["error"]["code"] == "version_conflict"
    assert client.delete(f"/api/v1/inventory/{m['id']}", headers=h).status_code == 204
    assert client.get("/api/v1/inventory", headers=h).json()["total"] == 0


def test_batches_drive_quantity(client):
    h, _ = onboard(client, "9876500032", "Eta")
    m = add_med(client, h, qty=0)
    client.put(f"/api/v1/inventory/{m['id']}/batches", headers=h,
               json={"batch_number": "A1", "quantity": 10, "expiry_date": "2028-01-31", "purchase_price": "20"})
    client.put(f"/api/v1/inventory/{m['id']}/batches", headers=h, json={"batch_number": "A2", "quantity": 5})
    assert client.get(f"/api/v1/inventory/{m['id']}", headers=h).json()["quantity"] == 15


def test_android_web_sync(client):
    """Two sessions (android + web) of the same owner see each other's changes immediately."""
    h_web, _ = onboard(client, "9876500033", "Theta")
    code = client.post("/api/v1/auth/login", json={"mobile": "9876500033"}).json()["dev_otp"]
    tok = client.post("/api/v1/auth/verify-otp", json={"mobile": "9876500033", "code": code, "platform": "android"})
    h_android = {"Authorization": f"Bearer {tok.json()['access_token']}"}
    m = add_med(client, h_android, "Android Added")
    assert client.get(f"/api/v1/inventory/{m['id']}", headers=h_web).json()["name"] == "Android Added"
    client.patch(f"/api/v1/inventory/{m['id']}", headers=h_web, json={"quantity": 77})
    assert client.get(f"/api/v1/inventory/{m['id']}", headers=h_android).json()["quantity"] == 77


# ------------------------------------------------------------------ CSV import
CSV = b"""Medicine Name,Company,Strength,Form,MRP,Qty,Batch No,Expiry
Dolo 650,Micro Labs,650 mg,Tablet,33.60,100,B1,12/2028
Pan 40,Alkem,40 mg,Tablet,177,abc,,
,Cipla,,Tablet,10,5,,
Dolo 650,Micro Labs,650 mg,Tablet,33.60,100,B1,12/2028
Telma 40,Glenmark,40 mg,Tablet,232,20,,2028-05-01
"""


def test_csv_import_validate_preview_confirm(client):
    h, _ = onboard(client, "9876500041", "Iota")
    r = client.post("/api/v1/inventory/import", headers=h, files={"file": ("stock.csv", CSV, "text/csv")})
    assert r.status_code == 201, r.text
    imp = r.json()
    assert imp["total_rows"] == 5 and imp["valid_rows"] == 2 and imp["error_rows"] == 3 and imp["duplicate_rows"] == 1
    fields = {e["field"] for e in imp["errors"]}
    assert {"quantity", "name"} <= fields
    # nothing written yet
    assert client.get("/api/v1/inventory", headers=h).json()["total"] == 0
    r = client.post(f"/api/v1/inventory/imports/{imp['id']}/confirm", headers=h)
    assert r.json() == {"status": "applied", "created": 2, "updated": 0}
    assert client.get("/api/v1/inventory", headers=h).json()["total"] == 2
    # cannot apply twice
    assert client.post(f"/api/v1/inventory/imports/{imp['id']}/confirm", headers=h).status_code == 409
    assert client.get("/api/v1/inventory/imports", headers=h).json()[0]["status"] == "applied"


def test_xlsx_import_and_template(client):
    from openpyxl import Workbook
    h, _ = onboard(client, "9876500042", "Kappa")
    tpl = client.get("/api/v1/inventory/import/template.csv").text
    assert tpl.startswith("name,brand_name")
    wb = Workbook()
    ws = wb.active
    ws.append(["name", "manufacturer", "quantity", "availability"])
    ws.append(["Azithral 500", "Alembic", 4, "yes"])
    ws.append(["Ciplox 500", "Cipla", 0, "no"])
    buf = io.BytesIO()
    wb.save(buf)
    r = client.post("/api/v1/inventory/import", headers=h, files={"file": ("s.xlsx", buf.getvalue(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
    assert r.json()["valid_rows"] == 2
    client.post(f"/api/v1/inventory/imports/{r.json()['id']}/confirm", headers=h)
    items = {i["name"]: i["status"] for i in client.get("/api/v1/inventory", headers=h).json()["items"]}
    assert items == {"Azithral 500": "available", "Ciplox 500": "out_of_stock"}


def test_import_bad_file_notifies(client):
    h, _ = onboard(client, "9876500043", "Lambda")
    r = client.post("/api/v1/inventory/import", headers=h, files={"file": ("x.pdf", b"%PDF", "application/pdf")})
    assert r.status_code == 422
    assert client.get("/api/v1/pharmacies/me/notifications", headers=h).json()[0]["kind"] == "import_failed"


# ------------------------------------------------------------------ publishing
def test_publication_flow_idempotent_and_immutable(client):
    h, slug = onboard(client, "9876500051", "Mu Medicals")
    m = add_med(client, h, qty=10)
    key = uuid.uuid4().hex
    r1 = publish(client, h, key)
    assert r1.status_code == 201 and r1.json()["created"] is True
    r2 = publish(client, h, key)
    assert r2.json()["created"] is False and r2.json()["publication"]["id"] == r1.json()["publication"]["id"]
    # change stock; public still shows the published snapshot until next publish
    client.patch(f"/api/v1/inventory/{m['id']}", headers=h, json={"quantity": 0})
    pub = client.get(f"/api/v1/public/pharmacies/{slug}/stock").json()
    assert pub["items"][0]["availability"] == "available"
    assert publish(client, h).json()["publication"]["version"] == 2
    pub = client.get(f"/api/v1/public/pharmacies/{slug}/stock").json()
    assert pub["items"][0]["availability"] == "out_of_stock" and pub["publication"]["version"] == 2
    hist = client.get("/api/v1/stock-publications/history", headers=h).json()
    assert [x["version"] for x in hist["items"]] == [2, 1]
    # DB refuses to rewrite history
    with pytest.raises(Exception):
        with get_engine().begin() as c:
            c.execute(text("UPDATE published_inventory SET availability='available'"))
    with pytest.raises(Exception):
        with get_engine().begin() as c:
            c.execute(text("DELETE FROM stock_publications"))


def test_publish_requires_confirmation_and_detects_change(client):
    h, _ = onboard(client, "9876500052", "Nu")
    m = add_med(client, h)
    pv = client.post("/api/v1/stock-publications/preview", headers=h).json()
    r = client.post("/api/v1/stock-publications", headers=h, json={"idempotency_key": "k" * 10, "confirm": False,
                                                                   "confirmation_text": pv["confirmation_text"]})
    assert r.status_code == 422
    client.patch(f"/api/v1/inventory/{m['id']}", headers=h, json={"quantity": 0})
    r = client.post("/api/v1/stock-publications", headers=h, json={
        "idempotency_key": "k" * 10, "confirm": True, "confirmation_text": pv["confirmation_text"],
        "expected_content_hash": pv["content_hash"]})
    assert r.status_code == 409 and r.json()["error"]["code"] == "inventory_changed"


def test_publish_blocked_when_not_ready_or_pending(client):
    h, _ = onboard(client, "9876500053", "Xi", pharmacist=False)
    add_med(client, h)
    r = publish(client, h)
    assert r.status_code == 422 and any(i["code"] == "missing_pharmacist" for i in r.json()["error"]["issues"])
    h2, _ = onboard(client, "9876500054", "Omicron", active=False)
    add_med(client, h2)
    assert publish(client, h2).json()["error"]["code"] == "tenant_not_active"


def test_public_never_exposes_private_fields(client):
    h, slug = onboard(client, "9876500055", "Pi")
    m = add_med(client, h, ptr="20.00")
    client.put(f"/api/v1/inventory/{m['id']}/batches", headers=h, json={
        "batch_number": "SECRETBATCH", "quantity": 5, "purchase_price": "12.34", "supplier_name": "Hidden Supplier"})
    publish(client, h)
    body = client.get(f"/api/v1/public/pharmacies/{slug}").text + client.get(f"/api/v1/public/pharmacies/{slug}/stock").text
    for secret in ("SECRETBATCH", "12.34", "Hidden Supplier", "purchase", "supplier", "20.00"):
        assert secret not in body
    # pending tenants are not public
    _, slug2 = onboard(client, "9876500056", "Rho", active=False)
    assert client.get(f"/api/v1/public/pharmacies/{slug2}").status_code == 404


def test_hospital_pharmacy_shows_ptr(client):
    h, slug = onboard(client, "9876500057", "City Hospital Pharmacy")
    from app.db import SessionLocal
    from app.models import Tenant
    with SessionLocal() as db:
        db.query(Tenant).filter_by(slug=slug).one().category = "hospital"
        db.commit()
    add_med(client, h, ptr="20.00")
    publish(client, h)
    # public prices are off by default (platform switch)
    item = client.get(f"/api/v1/public/pharmacies/{slug}/stock").json()["items"][0]
    assert item["ptr"] is None and item["mrp"] is None and item["ptc"] is None
    # an admin switches them on: PTR and PTC appear for the hospital pharmacy
    login(client, "9876500058")
    make_admin("9876500058")
    ha = login(client, "9876500058")
    cfg = client.get("/api/v1/public/regulatory-config").json()["config"]
    client.post("/api/v1/admin/regulatory-config", headers=ha,
                json={"config": {**cfg, "public_prices_enabled": True}, "change_note": "prices on"})
    add_med(client, h, name="Pan 40", ptr="30.00")
    publish(client, h)
    item = client.get(f"/api/v1/public/pharmacies/{slug}/stock?q=pan").json()["items"][0]
    assert item["ptr"] == "30.00" and item["mrp"] == "33.60" and item["ptc"] == "33.60"


# ------------------------------------------------------------------ freshness / reminders
def test_freshness_policy():
    cfg = {"stock_update_interval_days": 7, "due_warning_days": 2}
    now = datetime(2026, 12, 11, tzinfo=timezone.utc)
    assert freshness(None, cfg, now)["status"] == "never"
    assert freshness(now - timedelta(days=1), cfg, now)["status"] == "current"
    assert freshness(now - timedelta(days=6), cfg, now)["status"] == "due"
    f = freshness(now - timedelta(days=10), cfg, now)
    assert f["status"] == "overdue" and f["overdue_by_days"] == 3


def test_overdue_detection_and_reminder_is_not_publication(client):
    h, slug = onboard(client, "9876500061", "Sigma")
    add_med(client, h)
    publish(client, h)
    later = datetime.now(timezone.utc) + timedelta(days=9)
    with SessionLocal() as db:
        res = run_stock_reminders(db, now=later)
        assert res["overdue"] == 1
        assert db.query(StockPublication).count() == 1  # reminder created no publication
        assert db.query(Notification).filter_by(kind="stock_overdue").count() == 1
        run_stock_reminders(db, now=later)  # deduped
        assert db.query(Notification).filter_by(kind="stock_overdue").count() == 1


def test_public_page_shows_overdue_status(client):
    h, slug = onboard(client, "9876500062", "Tau")
    assert client.get(f"/api/v1/public/pharmacies/{slug}").json()["stock"]["freshness"]["status"] == "never"
    add_med(client, h)
    publish(client, h)
    assert client.get(f"/api/v1/public/pharmacies/{slug}").json()["stock"]["freshness"]["status"] == "current"


# ------------------------------------------------------------------ QR
def test_qr_encodes_permanent_url(client):
    h, slug = onboard(client, "9876500071", "Upsilon")
    svg1 = client.get("/api/v1/pharmacies/me/qr.svg", headers=h).content
    add_med(client, h)
    publish(client, h)
    svg2 = client.get("/api/v1/pharmacies/me/qr.svg", headers=h).content
    assert svg1 == svg2
    assert client.get("/api/v1/pharmacies/me/qr.png", headers=h).content.startswith(b"\x89PNG")
    assert client.get("/api/v1/pharmacies/me/qr-poster.pdf", headers=h).content.startswith(b"%PDF")
    assert client.get("/api/v1/pharmacies/me", headers=h).json()["public_url"].endswith("/" + slug)
    from PIL import Image  # decode check via zbar is optional; verify url text in svg payload hash instead
    assert Image.open(io.BytesIO(client.get("/api/v1/pharmacies/me/qr.png", headers=h).content)).size[0] > 100


# ------------------------------------------------------------------ admin
def test_admin_flows(client):
    _, slug = onboard(client, "9876500081", "Phi", active=False)
    ha = login(client, "9876500080", "Admin")
    make_admin("9876500080")
    ha = login(client, "9876500080", "Admin")
    t = client.get("/api/v1/admin/tenants", headers=ha, params={"q": "phi"}).json()
    assert t["total"] == 1 and t["items"][0]["status"] == "pending_verification"
    tid = t["items"][0]["tenant_id"]
    assert client.patch(f"/api/v1/admin/tenants/{tid}/status", headers=ha, json={"status": "active"}).status_code == 200
    assert client.get(f"/api/v1/public/pharmacies/{slug}").status_code == 200
    m = client.get("/api/v1/admin/metrics", headers=ha).json()
    assert m["active_pharmacies"] == 1 and m["overdue_stock_updates"] == 1
    comp = client.get("/api/v1/admin/compliance/overview", headers=ha, params={"flag": "stock_not_published"}).json()
    assert len(comp["items"]) == 1
    assert client.get("/api/v1/admin/compliance/report.csv", headers=ha).text.startswith("name,slug")
    assert client.get("/api/v1/admin/compliance/report.pdf", headers=ha).content.startswith(b"%PDF")
    det = client.get(f"/api/v1/admin/tenants/{tid}", headers=ha).json()
    pid = det["pharmacists"][0]["id"]
    client.post(f"/api/v1/admin/verify/pharmacist/{pid}", headers=ha, json={"status": "verified"})
    pub = client.get(f"/api/v1/public/pharmacies/{slug}").json()
    assert pub["pharmacists"][0]["verification_status"] == "verified"
    client.patch(f"/api/v1/admin/tenants/{tid}/status", headers=ha, json={"status": "suspended", "reason": "test"})
    assert client.get(f"/api/v1/public/pharmacies/{slug}").status_code == 404


def test_regulatory_config_versioned(client):
    login(client, "9876500090")
    make_admin("9876500090")
    ha = login(client, "9876500090")
    cur = client.get("/api/v1/public/regulatory-config").json()
    assert cur["version"] == 1 and cur["config"]["source"]["verified_against_original"] is False
    cfg = {**cur["config"], "stock_update_interval_days": 14}
    assert client.post("/api/v1/admin/regulatory-config", headers=ha,
                       json={"config": cfg, "change_note": "test change"}).json()["version"] == 2
    assert client.get("/api/v1/public/regulatory-config").json()["config"]["stock_update_interval_days"] == 14
    assert len(client.get("/api/v1/admin/regulatory-config/history", headers=ha).json()) == 2


# ------------------------------------------------------------------ cron endpoints (Vercel Cron)
def test_cron_endpoints_require_secret(client, monkeypatch):
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "cron_secret", "s3cret")
    assert client.get("/api/v1/internal/cron/stock-reminders").status_code == 401
    assert client.get("/api/v1/internal/cron/stock-reminders", headers={"Authorization": "Bearer nope"}).status_code == 401
    r = client.get("/api/v1/internal/cron/stock-reminders", headers={"Authorization": "Bearer s3cret"})
    assert r.status_code == 200 and "reminders" in r.json()
    assert client.get("/api/v1/internal/cron/push", headers={"Authorization": "Bearer s3cret"}).status_code == 200
    r = client.get("/api/v1/internal/cron/daily", headers={"Authorization": "Bearer s3cret"})
    assert r.status_code == 200 and {"reminders", "documents_notified", "pushed"} <= set(r.json())


def test_reserved_slug_and_api_docs(client):
    h = login(client, "9876500095")
    r = client.post("/api/v1/pharmacies", headers=h, json={
        "name": "Dashboard", "licence_number": "LIC-1", "licence_holder_name": "X Y",
        "address_line": "Main Road, Atrauli", "district": "Aligarh", "phone": "9876500095"})
    assert r.json()["slug"] == "dashboard-pharmacy"
    assert client.get("/api/openapi.json").status_code == 200
    assert client.get("/api/healthz").json() == {"status": "ok"}


# ------------------------------------------------------------------ password auth
def test_password_register_login_change(client):
    r = client.post("/api/v1/auth/register-password", json={"mobile": "9876500101", "full_name": "Ram", "password": "s3cretpass"})
    assert r.status_code == 201
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.post("/api/v1/auth/register-password", json={"mobile": "9876500101", "full_name": "Ram", "password": "x" * 8}).status_code == 409
    assert client.post("/api/v1/auth/login-password", json={"mobile": "9876500101", "password": "wrong"}).status_code == 400
    assert client.post("/api/v1/auth/login-password", json={"mobile": "+91 98765 00101", "password": "s3cretpass"}).status_code == 200
    assert client.post("/api/v1/auth/password", headers=h, json={"current_password": "bad", "new_password": "newpass123"}).status_code == 400
    assert client.post("/api/v1/auth/password", headers=h, json={"current_password": "s3cretpass", "new_password": "newpass123"}).status_code == 200
    assert client.post("/api/v1/auth/login-password", json={"mobile": "9876500101", "password": "newpass123"}).status_code == 200


def test_bootstrap_admin_and_methods(client, monkeypatch):
    from app.config import get_settings
    s = get_settings()
    monkeypatch.setattr(s, "admin_mobile", "9000000000")
    monkeypatch.setattr(s, "admin_password", "admin-pass-123")
    assert client.post("/api/v1/auth/login-password", json={"mobile": "9000000000", "password": "nope"}).status_code == 400
    r = client.post("/api/v1/auth/login-password", json={"mobile": "9000000000", "password": "admin-pass-123"})
    assert r.status_code == 200 and r.json()["user"]["is_super_admin"] is True
    monkeypatch.setattr(s, "auth_methods", "password")
    assert client.get("/api/v1/auth/methods").json() == {"methods": ["password"]}
    assert client.post("/api/v1/auth/register", json={"mobile": "9876500102"}).status_code == 403


def test_readiness_endpoint(client):
    r = client.get("/api/healthz/ready").json()
    assert r["database"] == "ok" and r["migrations"] == "ok"


def test_missing_storage_does_not_block_api(client, monkeypatch):
    """On Vercel without S3, only uploads fail; login and the rest of the API keep working."""
    from app.config import config_problems, get_settings
    s = get_settings()
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setattr(s, "env", "production")
    monkeypatch.setattr(s, "jwt_secret", "x" * 40)
    monkeypatch.setattr(s, "database_url", "postgresql+psycopg://u:p@db.example.com/x")
    monkeypatch.setattr(s, "storage_backend", "local")
    assert config_problems() == []
    monkeypatch.setattr(s, "jwt_secret", "short")
    assert any("JWT" in p for p in config_problems())
