import json
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import TenantContext, get_tenant_context, require_owner
from ..models import MedicineBatch, StockImport, StockImportError, utcnow
from ..schemas import BatchIn, BatchOut, InventoryItemOut, MedicineIn, MedicinePatch, Page
from ..services import importer
from ..services.common import audit, medicine_dedupe_key
from ..services.inventory import create_medicine, list_inventory, recompute_quantity_from_batches, tenant_medicine, to_item
from ..services.notify import notify
from ..services.storage import sha256_bytes

router = APIRouter(prefix="/api/v1/inventory", tags=["inventory"])


@router.get("", response_model=Page[InventoryItemOut])
def list_(q: str | None = None, status: str | None = Query(None, pattern="^(available|out_of_stock)$"),
          manufacturer: str | None = None, page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
          sort: str = "name", ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    items, total = list_inventory(db, ctx.tenant_id, q=q, status=status, manufacturer=manufacturer, page=page,
                                  page_size=page_size, sort=sort)
    return Page(items=items, total=total, page=page, page_size=page_size)


@router.post("", response_model=InventoryItemOut, status_code=201)
def create(body: MedicineIn, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    m = create_medicine(db, ctx.tenant_id, ctx.user.id, body.model_dump())
    audit(db, "inventory.created", actor=ctx.user, tenant_id=ctx.tenant_id, entity="medicine", entity_id=m.id)
    db.commit()
    return to_item(m)


@router.get("/export.csv")
def export_csv(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    """Current operational stock in the same columns as the import template, so it can be edited and re-uploaded."""
    import csv
    import io
    from ..models import Medicine, OperationalInventory
    cols = ("name", "brand_name", "generic_name", "composition", "strength", "dosage_form", "pack_size",
            "manufacturer", "barcode", "mrp", "quantity")
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(cols)
    rows = db.execute(select(Medicine, OperationalInventory).join(OperationalInventory, OperationalInventory.medicine_id == Medicine.id)
                      .where(Medicine.tenant_id == ctx.tenant_id, Medicine.deleted_at.is_(None)).order_by(Medicine.name)).all()
    for m, inv in rows:
        w.writerow([getattr(m, c) for c in cols[:10]] + [inv.quantity])
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{ctx.tenant.slug}-stock.csv"'})


@router.get("/import/template.csv")
def template():
    body = ",".join(importer.TEMPLATE_HEADER) + "\n" + ",".join(importer.TEMPLATE_EXAMPLE) + "\n"
    return Response(body, media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="dawayein-stock-template.csv"'})


@router.post("/import", status_code=201)
async def upload_import(request: Request, file: UploadFile = File(...), mapping: str | None = Form(None),
                        ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    """Parse + validate only. Nothing changes until POST /imports/{id}/confirm."""
    data = await file.read(10 * 1024 * 1024 + 1)
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(413, detail={"code": "file_too_large", "message": "Max 10 MB"})
    try:
        mp = {k: int(v) for k, v in json.loads(mapping).items()} if mapping else None
    except (ValueError, AttributeError):
        raise HTTPException(400, detail={"code": "bad_mapping", "message": "mapping must be JSON {field: columnIndex}"})
    try:
        imp = importer.create_import(db, ctx.tenant_id, ctx.user.id, file.filename or "upload.csv", data,
                                     sha256_bytes(data), mp)
    except importer.ImportParseError as e:
        notify(db, ctx.tenant_id, "import_failed", "Stock import failed", str(e), f"imp-fail:{sha256_bytes(data)[:16]}")
        db.commit()
        raise HTTPException(422, detail={"code": "import_parse_error", "message": str(e)})
    if imp.status == "failed":
        notify(db, ctx.tenant_id, "import_failed", "Stock import failed",
               f"{imp.filename}: no valid rows. Open the import to see the errors.", f"imp:{imp.id}")
        db.commit()
    return _import_out(db, imp, include_rows=True)


def _get_import(db, ctx, import_id) -> StockImport:
    imp = db.scalars(select(StockImport).where(StockImport.id == import_id,
                                               StockImport.tenant_id == ctx.tenant_id)).first()
    if imp is None:
        raise HTTPException(404, detail={"code": "not_found", "message": "Import not found"})
    return imp


def _import_out(db, imp: StockImport, include_rows=False) -> dict:
    out = {c: getattr(imp, c) for c in ("filename", "status", "total_rows", "valid_rows", "error_rows",
                                        "duplicate_rows", "to_create", "to_update")}
    out.update(id=str(imp.id), created_at=imp.created_at.isoformat(),
               applied_at=imp.applied_at.isoformat() if imp.applied_at else None,
               column_mapping=imp.column_mapping, fields=importer.FIELDS)
    out["errors"] = [{"row_number": e.row_number, "field": e.field, "message": e.message, "severity": e.severity}
                     for e in db.scalars(select(StockImportError).where(StockImportError.import_id == imp.id)
                                         .order_by(StockImportError.row_number).limit(500))]
    if include_rows:
        out["preview"] = [{k: r.get(k) for k in ("row_number", "name", "strength", "manufacturer", "quantity",
                                                 "mrp", "availability", "batch_number", "expiry_date", "action",
                                                 "valid")} for r in imp.parsed_rows[:300]]
    return out


@router.get("/imports")
def import_history(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    rows = db.scalars(select(StockImport).where(StockImport.tenant_id == ctx.tenant_id)
                      .order_by(StockImport.created_at.desc()).limit(50)).all()
    return [{"id": str(i.id), "filename": i.filename, "status": i.status, "total_rows": i.total_rows,
             "valid_rows": i.valid_rows, "error_rows": i.error_rows, "created_at": i.created_at.isoformat()}
            for i in rows]


@router.get("/imports/{import_id}")
def import_detail(import_id: uuid.UUID, ctx: TenantContext = Depends(get_tenant_context),
                  db: Session = Depends(get_db)):
    return _import_out(db, _get_import(db, ctx, import_id), include_rows=True)


@router.post("/imports/{import_id}/confirm")
def confirm_import(import_id: uuid.UUID, request: Request, ctx: TenantContext = Depends(get_tenant_context),
                   db: Session = Depends(get_db)):
    imp = _get_import(db, ctx, import_id)
    if imp.status != "validated":
        raise HTTPException(409, detail={"code": "import_not_pending", "message": f"Import is already {imp.status}"})
    try:
        res = importer.apply_import(db, imp, ctx.user.id)
        audit(db, "inventory.import_applied", actor=ctx.user, tenant_id=ctx.tenant_id, entity="stock_import",
              entity_id=imp.id, detail=res, request=request)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"status": "applied", **res}


@router.post("/imports/{import_id}/cancel")
def cancel_import(import_id: uuid.UUID, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    imp = _get_import(db, ctx, import_id)
    if imp.status == "validated":
        imp.status = "cancelled"
        db.commit()
    return {"status": imp.status}


@router.get("/{medicine_id}", response_model=InventoryItemOut)
def get_one(medicine_id: uuid.UUID, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    return to_item(tenant_medicine(db, ctx.tenant_id, medicine_id))


@router.patch("/{medicine_id}", response_model=InventoryItemOut)
def patch(medicine_id: uuid.UUID, body: MedicinePatch, ctx: TenantContext = Depends(get_tenant_context),
          db: Session = Depends(get_db)):
    m = tenant_medicine(db, ctx.tenant_id, medicine_id)
    inv = m.inventory
    if body.expected_version is not None and body.expected_version != inv.version:
        raise HTTPException(409, detail={"code": "version_conflict",
                                         "message": "This medicine was changed on another device. Reload and retry.",
                                         "current": to_item(m).model_dump(mode="json")})
    data = body.model_dump(exclude_unset=True, exclude={"expected_version", "clear_status_override"})
    for k in ("quantity", "low_stock_threshold", "status_override"):
        if k in data:
            setattr(inv, k, data.pop(k))
    if body.clear_status_override:
        inv.status_override = None
    for k, v in data.items():
        setattr(m, k, v)
    m.dedupe_key = medicine_dedupe_key(m.name, m.strength, m.dosage_form, m.manufacturer, m.pack_size)
    inv.version += 1
    inv.last_modified_by = ctx.user.id
    inv.last_modified_at = utcnow()
    audit(db, "inventory.updated", actor=ctx.user, tenant_id=ctx.tenant_id, entity="medicine", entity_id=m.id,
          detail={"fields": list(body.model_dump(exclude_unset=True))})
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(409, detail={"code": "duplicate_medicine", "message": "Another medicine has the same details"})
    db.refresh(m)
    return to_item(m)


@router.delete("/{medicine_id}", status_code=204)
def delete(medicine_id: uuid.UUID, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    """Soft delete. Past publications keep their copy; the next publication drops it."""
    m = tenant_medicine(db, ctx.tenant_id, medicine_id)
    m.deleted_at = utcnow()
    m.inventory.last_modified_at = utcnow()
    audit(db, "inventory.deleted", actor=ctx.user, tenant_id=ctx.tenant_id, entity="medicine", entity_id=m.id)
    db.commit()


# ----------------------------------------------------------------- batches (private)
@router.get("/{medicine_id}/batches", response_model=list[BatchOut])
def batches(medicine_id: uuid.UUID, ctx: TenantContext = Depends(require_owner), db: Session = Depends(get_db)):
    tenant_medicine(db, ctx.tenant_id, medicine_id)
    return db.scalars(select(MedicineBatch).where(MedicineBatch.medicine_id == medicine_id,
                                                  MedicineBatch.tenant_id == ctx.tenant_id,
                                                  MedicineBatch.deleted_at.is_(None))
                      .order_by(MedicineBatch.expiry_date)).all()


@router.put("/{medicine_id}/batches", response_model=BatchOut)
def upsert_batch(medicine_id: uuid.UUID, body: BatchIn, ctx: TenantContext = Depends(get_tenant_context),
                 db: Session = Depends(get_db)):
    m = tenant_medicine(db, ctx.tenant_id, medicine_id)
    b = db.scalars(select(MedicineBatch).where(MedicineBatch.medicine_id == m.id,
                                               MedicineBatch.tenant_id == ctx.tenant_id,
                                               MedicineBatch.batch_number == body.batch_number)).first()
    if b is None:
        b = MedicineBatch(tenant_id=ctx.tenant_id, medicine_id=m.id, batch_number=body.batch_number)
        db.add(b)
    for k, v in body.model_dump().items():
        setattr(b, k, v)
    b.deleted_at = None
    db.flush()
    recompute_quantity_from_batches(db, m.inventory)
    m.inventory.last_modified_by = ctx.user.id
    m.inventory.last_modified_at = utcnow()
    db.commit()
    return b
