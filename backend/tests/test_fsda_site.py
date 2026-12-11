"""Server-rendered public pages, the FSDA rules checklist and the public price switch."""
from app.db import SessionLocal
from app.models import Tenant
from tests.conftest import add_med, login, make_admin, onboard, publish


def _admin(client, mobile="9876509990"):
    login(client, mobile)
    make_admin(mobile)
    return login(client, mobile)


def test_disclosure_page_shows_every_reported_field(client):
    h, slug = onboard(client, "9876509001", "Sant Medical")
    client.put("/api/v1/pharmacies/me/licence", headers=h, json={
        "licence_number": "UP-ALG-20B-777", "licence_form": "20B/21B", "issuing_authority": "Licensing Authority, Aligarh",
        "valid_until": "2030-06-20"})
    add_med(client, h)
    publish(client, h)
    r = client.get(f"/{slug}")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    html = r.text
    for want in ("Sant Medical", "UP-ALG-20B-777", "Form 20B/21B", "20 Jun 2030", "Licensing Authority, Aligarh",
                 "Sant Medical Owner", "Main Road, Atrauli", "R. Pharmacist", "UPPC-123",
                 "Stock list is up to date", "FSDA/OC/2026-27/3208", "does not certify"):
        assert want in html, want
    assert "<script" not in html  # works without JavaScript


def test_stock_pages_csv_and_removed_pages(client):
    h, slug = onboard(client, "9876509002", "Kappa Medical")
    add_med(client, h, name="Dolo 650", generic_name="Paracetamol")
    publish(client, h)
    add_med(client, h, name="Azithral 500", qty=0)
    publish(client, h)
    s = client.get(f"/{slug}/stock").text
    assert "Dolo 650" in s and "Azithral 500" in s and "Out of stock" in s
    assert "33.60" not in s and "Prices are not shown" in s  # prices off by default
    f = client.get(f"/{slug}/stock?q=paraceta").text
    assert "Dolo 650" in f and "Azithral 500" not in f
    old = client.get(f"/{slug}/stock?v=1").text
    assert "Older stock list (version 1)" in old and "Azithral 500" not in old
    assert client.get(f"/{slug}/stock?v=9").status_code == 404
    csv = client.get(f"/{slug}/stock.csv")
    assert csv.headers["content-type"].startswith("text/csv") and "Azithral 500" in csv.text and "33.60" not in csv.text
    # the update history and QR poster pages are no longer part of the public site
    assert client.get(f"/{slug}/updates").status_code == 404
    assert client.get(f"/{slug}/counter").status_code == 404
    home = client.get(f"/{slug}").text
    assert f"/{slug}/updates" not in home and f"/{slug}/counter" not in home
    assert client.get(f"/{slug}/qr.png").content.startswith(b"\x89PNG")
    assert client.get(f"/{slug}/qr.svg").headers["content-type"].startswith("image/svg")
    assert slug in client.get("/sitemap.xml").text
    assert "Sitemap:" in client.get("/robots.txt").text


def test_site_hides_private_data_and_unlisted_pharmacies(client):
    h, slug = onboard(client, "9876509003", "Lambda")
    m = add_med(client, h, ptr="20.00")
    client.put(f"/api/v1/inventory/{m['id']}/batches", headers=h, json={
        "batch_number": "SECRETBATCH", "quantity": 5, "purchase_price": "12.34", "supplier_name": "Hidden Supplier"})
    publish(client, h)
    body = "".join(client.get(f"/{slug}{p}").text for p in ("", "/stock", "/stock.csv"))
    for secret in ("SECRETBATCH", "12.34", "Hidden Supplier", "20.00"):
        assert secret not in body
    _, pending = onboard(client, "9876509004", "Mu", active=False)
    assert client.get(f"/{pending}").status_code == 404
    assert client.get("/no-such-shop").status_code == 404
    assert client.get("/dashboard").status_code == 404  # reserved slug never resolves to a shop
    assert client.get("/api/healthz").json() == {"status": "ok"}  # API routes not shadowed


def test_compliance_checklist(client):
    h, slug = onboard(client, "9876509005", "Nu")
    rules = {r["id"]: r for r in client.get("/api/v1/pharmacies/me/compliance", headers=h).json()["rules"]}
    assert rules["licence_details"]["status"] == "met"
    assert rules["pharmacist_details"]["status"] == "missing"  # no photo yet
    assert rules["weekly_stock"]["status"] == "missing"
    assert rules["licence_form_validity"]["status"] == "warning"
    assert rules["counter_url_qr"]["status"] == "manual"
    assert rules["ptr_ptc"]["status"] == "not_applicable"
    add_med(client, h)
    publish(client, h)
    rules = {r["id"]: r for r in client.get("/api/v1/pharmacies/me/compliance", headers=h).json()["rules"]}
    assert rules["weekly_stock"]["status"] == "met"
    # hospital pharmacy: PTR/PTC flagged while public prices are switched off
    with SessionLocal() as db:
        db.query(Tenant).filter_by(slug=slug).one().category = "hospital"
        db.commit()
    rules = {r["id"]: r for r in client.get("/api/v1/pharmacies/me/compliance", headers=h).json()["rules"]}
    assert rules["ptr_ptc"]["status"] == "missing"
    ha = _admin(client)
    with SessionLocal() as db:
        tid = db.query(Tenant).filter_by(slug=slug).one().id
    assert client.get(f"/api/v1/admin/tenants/{tid}/compliance", headers=ha).status_code == 200


def test_prices_follow_switch_on_site(client):
    h, slug = onboard(client, "9876509006", "Xi Hospital Pharmacy")
    with SessionLocal() as db:
        db.query(Tenant).filter_by(slug=slug).one().category = "hospital"
        db.commit()
    ha = _admin(client)
    cfg = client.get("/api/v1/public/regulatory-config").json()["config"]
    assert cfg["public_prices_enabled"] is False
    client.post("/api/v1/admin/regulatory-config", headers=ha,
                json={"config": {**cfg, "public_prices_enabled": True}, "change_note": "prices on"})
    add_med(client, h, ptr="21.50")
    publish(client, h)
    s = client.get(f"/{slug}/stock").text
    assert "PTR" in s and "21.50" in s and "33.60" in s
    client.post("/api/v1/admin/regulatory-config", headers=ha,
                json={"config": {**cfg, "public_prices_enabled": False}, "change_note": "prices off"})
    s = client.get(f"/{slug}/stock").text
    assert "21.50" not in s and "33.60" not in s  # switching off hides already-published prices


def test_ten_website_templates_render_and_preview(client):
    from app.site_templates import TEMPLATES
    cat = client.get("/api/v1/public/site-templates").json()
    assert len(cat) == 10 and len({t["id"] for t in cat}) == 10 and [t["id"] for t in cat if t["default"]] == ["classic"]
    h, slug = onboard(client, "9876509010", "Template Medical")
    add_med(client, h, name="Dolo 650")
    publish(client, h)
    plain = client.get(f"/{slug}")
    assert plain.headers["x-frame-options"] == "DENY" and "Template preview" not in plain.text
    for tid, t in TEMPLATES.items():
        for path in ("", "/stock"):
            r = client.get(f"/{slug}{path}?preview={tid}")
            assert r.status_code == 200, (tid, path)
            assert r.headers["x-frame-options"] == "SAMEORIGIN" and r.headers["cache-control"] == "no-store"
            assert 'name="robots" content="noindex"' in r.text and t["name"] in r.text
            assert "Drug licence" in r.text or "Dolo 650" in r.text
            assert f"/{slug}/stock?preview={tid}" in r.text  # navigation keeps the preview
            assert "&#34;" not in r.text.split("</style>")[0]  # CSS not HTML-escaped
    # an unknown preview value is ignored
    r = client.get(f"/{slug}?preview=<script>")
    assert r.status_code == 200 and "<script>" not in r.text and r.headers["x-frame-options"] == "DENY"
