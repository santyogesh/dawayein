"""Server-rendered public website for each pharmacy (multi-page, no JavaScript needed).

  /{slug}             Mandatory disclosure: licence, licence holder, premises, pharmacists, stock status
  /{slug}/stock       Weekly published stock list (search, filter, paging; ?v=N for an older list)
  /{slug}/stock.csv   The same list as CSV
  /{slug}/updates     Every weekly stock publication with its date
  /{slug}/counter     Printable counter display with the website address and QR code
  /{slug}/qr.svg|png  Permanent QR code for the page

Each pharmacy gets real, crawlable URLs that work without login, which is what the reported
UP FSDA rule asks for. Reads only published snapshots and approved profile fields, like the public API.
"""
import csv
import io
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, Response
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..freshness import freshness
from ..models import Pharmacist, Pharmacy, PharmacyLicence, PublishedInventory, StockPublication, Tenant
from ..regulatory import current_config, merged_with_defaults, public_price_fields
from ..services import plans
from ..schemas import RESERVED_SLUGS, SLUG_RE
from ..services import qr
from ..services.publishing import latest_publication

router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))
IST = timezone(timedelta(hours=5, minutes=30))
PAGE_SIZE = 100
CACHE = {"Cache-Control": "public, max-age=60, stale-while-revalidate=300"}
AVAIL = {"available": "Available", "low_stock": "Low stock", "out_of_stock": "Out of stock"}


def ist(dt, with_time: bool = True) -> str:
    if dt is None:
        return "—"
    if isinstance(dt, datetime):
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        dt = dt.astimezone(IST)
        return dt.strftime("%d %b %Y, %I:%M %p IST" if with_time else "%d %b %Y")
    return dt.strftime("%d %b %Y")


templates.env.filters["ist"] = ist
templates.env.filters["ist_date"] = lambda d: ist(d, with_time=False)
templates.env.filters["iso_date"] = lambda s: ist(date.fromisoformat(s), with_time=False) if s else ""
templates.env.globals["AVAIL"] = AVAIL


class NotFound(Exception):
    pass


def _ctx(db: Session, slug: str) -> dict:
    slug = slug.lower()
    if not SLUG_RE.match(slug) or slug in RESERVED_SLUGS:
        raise NotFound
    t = db.scalars(select(Tenant).where(Tenant.slug == slug, Tenant.status == "active",
                                        Tenant.deleted_at.is_(None))).first()
    if t is None:
        raise NotFound
    ph = db.scalars(select(Pharmacy).where(Pharmacy.tenant_id == t.id)).one()
    licences = db.scalars(select(PharmacyLicence).where(PharmacyLicence.tenant_id == t.id,
                                                        PharmacyLicence.deleted_at.is_(None))
                          .order_by(PharmacyLicence.created_at)).all()
    pharmacists = db.scalars(select(Pharmacist).where(Pharmacist.tenant_id == t.id, Pharmacist.deleted_at.is_(None))
                             .order_by(Pharmacist.is_primary.desc(), Pharmacist.created_at)).all()
    cfg = merged_with_defaults(current_config(db).config)
    pub = latest_publication(db, t.id)
    pf = public_price_fields(cfg, t.category)
    return {"t": t, "ph": ph, "licences": licences, "pharmacists": pharmacists, "cfg": cfg, "pub": pub,
            "fresh": freshness(pub.published_at if pub else None, cfg), "url": qr.pharmacy_url(t.slug),
            "base": f"/{t.slug}", "src": cfg["source"],
            "price_fields": pf, "show_ptr": "ptr" in pf, "show_ptc": bool(pf & {"ptc", "mrp"}),
            "show_mrp": "mrp" in pf,
            # Premium plan: the pharmacy's own colours and banner line (validated hex colours, see ThemeIn)
            "theme": ph.theme if ph.theme and plans.features(db, t.id)["custom_theme"] else None}


def _not_found(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "site/not_found.html", {}, status_code=404)


def _img(doc_id) -> str | None:
    return f"/api/v1/public/images/{doc_id}" if doc_id else None


@router.get("/robots.txt", response_class=PlainTextResponse)
def robots(request: Request):
    base = str(request.base_url).rstrip("/")
    return f"User-agent: *\nAllow: /\nDisallow: /api/\nDisallow: /dashboard/\nSitemap: {base}/sitemap.xml\n"


@router.get("/sitemap.xml")
def sitemap(db: Session = Depends(get_db)):
    slugs = db.scalars(select(Tenant.slug).where(Tenant.status == "active", Tenant.deleted_at.is_(None))
                       .order_by(Tenant.slug)).all()
    urls = "".join(f"<url><loc>{qr.pharmacy_url(s)}</loc></url><url><loc>{qr.pharmacy_url(s)}/stock</loc></url>"
                   for s in slugs)
    return Response('<?xml version="1.0" encoding="UTF-8"?>'
                    f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>',
                    media_type="application/xml", headers=CACHE)


@router.get("/{slug}", response_class=HTMLResponse)
def disclosure(slug: str, request: Request, db: Session = Depends(get_db)):
    try:
        c = _ctx(db, slug)
    except NotFound:
        return _not_found(request)
    c["img"] = _img
    return templates.TemplateResponse(request, "site/disclosure.html", {**c, "active": "home"}, headers=CACHE)


def _stock_query(pub: StockPublication, q: str | None, availability: str | None):
    base = select(PublishedInventory).where(PublishedInventory.publication_id == pub.id)
    if q:
        like = f"%{q.lower()}%"
        base = base.where(or_(func.lower(PublishedInventory.name).like(like),
                              func.lower(PublishedInventory.brand_name).like(like),
                              func.lower(PublishedInventory.generic_name).like(like),
                              func.lower(PublishedInventory.composition).like(like),
                              func.lower(PublishedInventory.manufacturer).like(like)))
    if availability == "in_stock":
        base = base.where(PublishedInventory.availability != "out_of_stock")
    elif availability in AVAIL:
        base = base.where(PublishedInventory.availability == availability)
    return base


def _publication(db: Session, c: dict, v: int | None) -> StockPublication | None:
    if v is None:
        return c["pub"]
    return db.scalars(select(StockPublication).where(StockPublication.tenant_id == c["t"].id,
                                                     StockPublication.version == v)).first()


@router.get("/{slug}/stock", response_class=HTMLResponse)
def stock(slug: str, request: Request, q: str | None = Query(None, max_length=80),
          availability: str | None = Query(None, max_length=20), page: int = Query(1, ge=1, le=10000),
          v: int | None = Query(None, ge=1), db: Session = Depends(get_db)):
    try:
        c = _ctx(db, slug)
    except NotFound:
        return _not_found(request)
    pub = _publication(db, c, v)
    if v is not None and pub is None:
        return _not_found(request)
    rows, total = [], 0
    if pub is not None:
        base = _stock_query(pub, q, availability)
        total = db.scalar(select(func.count()).select_from(base.subquery()))
        rows = db.scalars(base.order_by(PublishedInventory.name).offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE)).all()
    pages = max(1, -(-total // PAGE_SIZE))
    return templates.TemplateResponse(request, "site/stock.html", {
        **c, "active": "stock", "view_pub": pub, "is_latest": pub is not None and c["pub"] is not None
        and pub.id == c["pub"].id, "rows": rows, "total": total, "page": page, "pages": pages,
        "q": q or "", "availability": availability or "", "v": v}, headers=CACHE)


@router.get("/{slug}/stock.csv")
def stock_csv(slug: str, request: Request, v: int | None = Query(None, ge=1), db: Session = Depends(get_db)):
    try:
        c = _ctx(db, slug)
    except NotFound:
        return _not_found(request)
    pub = _publication(db, c, v)
    if pub is None:
        return _not_found(request)
    pf = c["price_fields"]
    cols = ["name", "brand_name", "generic_name", "composition", "strength", "dosage_form", "pack_size",
            "manufacturer", "availability"]
    price_cols = [x for x in ("ptr", "selling_price", "mrp") if
                  (x == "ptr" and "ptr" in pf) or (x == "selling_price" and pf & {"ptc", "mrp"}) or (x == "mrp" and "mrp" in pf)]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([c["ph"].name, f"Stock list version {pub.version}", f"Published {ist(pub.published_at)}"])
    w.writerow(cols + [("ptc" if x == "selling_price" else x) for x in price_cols])
    for r in db.scalars(select(PublishedInventory).where(PublishedInventory.publication_id == pub.id)
                        .order_by(PublishedInventory.name)):
        w.writerow([getattr(r, k) or "" for k in cols] + [getattr(r, k) if getattr(r, k) is not None else ""
                                                         for k in price_cols])
    return Response(buf.getvalue(), media_type="text/csv; charset=utf-8", headers={
        **CACHE, "Content-Disposition": f'attachment; filename="{c["t"].slug}-stock-v{pub.version}.csv"'})


@router.get("/{slug}/updates", response_class=HTMLResponse)
def updates(slug: str, request: Request, db: Session = Depends(get_db)):
    try:
        c = _ctx(db, slug)
    except NotFound:
        return _not_found(request)
    pubs = db.scalars(select(StockPublication).where(StockPublication.tenant_id == c["t"].id)
                      .order_by(StockPublication.version.desc()).limit(200)).all()
    return templates.TemplateResponse(request, "site/updates.html", {**c, "active": "updates", "pubs": pubs},
                                      headers=CACHE)


@router.get("/{slug}/counter", response_class=HTMLResponse)
def counter(slug: str, request: Request, db: Session = Depends(get_db)):
    try:
        c = _ctx(db, slug)
    except NotFound:
        return _not_found(request)
    svg = qr.svg(c["url"]).decode()
    svg = svg[svg.index("<svg"):]  # drop the XML prolog so it can be inlined
    return templates.TemplateResponse(request, "site/counter.html", {**c, "active": "counter", "qr_svg": svg},
                                      headers=CACHE)


@router.get("/{slug}/qr.{fmt}")
def qr_image(slug: str, fmt: str, request: Request, db: Session = Depends(get_db)):
    try:
        c = _ctx(db, slug)
    except NotFound:
        return _not_found(request)
    if fmt == "svg":
        return Response(qr.svg(c["url"]), media_type="image/svg+xml", headers={"Cache-Control": "public, max-age=86400"})
    if fmt == "png":
        return Response(qr.png(c["url"]), media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})
    return _not_found(request)
