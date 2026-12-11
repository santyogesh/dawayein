import os
import uuid

os.environ.setdefault("DAWAYEIN_ENV", "test")
os.environ.setdefault("DAWAYEIN_DATABASE_URL",
                      "postgresql+psycopg://dawayein:dawayein@localhost:5432/dawayein_test")
os.environ.setdefault("DAWAYEIN_STORAGE_LOCAL_DIR", "/tmp/dawayein-test-uploads")
os.environ.setdefault("DAWAYEIN_AUTH_METHODS", "password,otp")

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.db import Base, SessionLocal, get_engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Tenant, User  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _migrate():
    here = os.path.dirname(os.path.dirname(__file__))
    cfg = Config(os.path.join(here, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(here, "alembic"))
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def _clean():
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with get_engine().begin() as c:
        c.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    yield


@pytest.fixture
def client():
    return TestClient(app)


def login(client, mobile: str, name: str = "Owner") -> dict:
    r = client.post("/api/v1/auth/register", json={"mobile": mobile, "full_name": name})
    assert r.status_code == 200, r.text
    code = r.json()["dev_otp"]
    r = client.post("/api/v1/auth/verify-otp", json={"mobile": mobile, "code": code, "platform": "web"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def make_admin(mobile: str):
    with SessionLocal() as db:
        u = db.query(User).filter_by(mobile=mobile).one()
        u.is_super_admin = True
        db.commit()


def activate(slug: str):
    with SessionLocal() as db:
        t = db.query(Tenant).filter_by(slug=slug).one()
        t.status = "active"
        db.commit()


def onboard(client, mobile: str, name: str, *, active: bool = True, pharmacist: bool = True) -> tuple[dict, str]:
    h = login(client, mobile, name + " Owner")
    r = client.post("/api/v1/pharmacies", headers=h, json={
        "name": name, "licence_number": f"LIC-{uuid.uuid4().hex[:6]}", "licence_holder_name": name + " Owner",
        "address_line": "Main Road, Atrauli", "district": "Aligarh", "phone": mobile, "pincode": "202280"})
    assert r.status_code == 201, r.text
    slug = r.json()["slug"]
    if pharmacist:
        r = client.post("/api/v1/pharmacies/me/pharmacists", headers=h,
                        json={"full_name": "R. Pharmacist", "registration_number": "UPPC-123"})
        assert r.status_code == 201, r.text
    if active:
        activate(slug)
    return h, slug


def add_med(client, h, name="Dolo 650", qty=10, **kw) -> dict:
    body = {"name": name, "manufacturer": "Micro Labs", "strength": "650 mg", "dosage_form": "Tablet",
            "mrp": "33.60", "quantity": qty, **kw}
    r = client.post("/api/v1/inventory", headers=h, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def publish(client, h, key=None):
    pv = client.post("/api/v1/stock-publications/preview", headers=h).json()
    r = client.post("/api/v1/stock-publications", headers=h, json={
        "idempotency_key": key or uuid.uuid4().hex, "confirm": True, "confirmation_text": pv["confirmation_text"],
        "expected_content_hash": pv["content_hash"], "client_platform": "web"})
    return r
