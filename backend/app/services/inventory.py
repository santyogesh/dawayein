import uuid
from datetime import date

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from ..models import Medicine, MedicineBatch, OperationalInventory
from ..schemas import InventoryItemOut
from .common import medicine_dedupe_key


def tenant_medicine(db: Session, tenant_id: uuid.UUID, medicine_id: uuid.UUID) -> Medicine:
    """Fetch a medicine ONLY if it belongs to the tenant. 404 otherwise (no existence leak)."""
    m = db.scalars(
        select(Medicine).options(selectinload(Medicine.inventory))
        .where(Medicine.id == medicine_id, Medicine.tenant_id == tenant_id, Medicine.deleted_at.is_(None))
    ).first()
    if m is None:
        raise HTTPException(404, detail={"code": "not_found", "message": "Medicine not found"})
    return m


def to_item(m: Medicine, nearest_expiry: date | None = None) -> InventoryItemOut:
    inv = m.inventory
    return InventoryItemOut(
        id=m.id, name=m.name, brand_name=m.brand_name, generic_name=m.generic_name, composition=m.composition,
        strength=m.strength, dosage_form=m.dosage_form, pack_size=m.pack_size, manufacturer=m.manufacturer,
        barcode=m.barcode, schedule=m.schedule, mrp=m.mrp, selling_price=m.selling_price, ptr=m.ptr,
        quantity=inv.quantity, low_stock_threshold=inv.low_stock_threshold, status=inv.status,
        status_override=inv.status_override, version=inv.version, last_modified_at=inv.last_modified_at,
        nearest_expiry=nearest_expiry,
    )


def create_medicine(db: Session, tenant_id, user_id, data: dict) -> Medicine:
    qty = data.pop("quantity", 0)
    thr = data.pop("low_stock_threshold", 5)
    override = data.pop("status_override", None)
    key = medicine_dedupe_key(data["name"], data.get("strength"), data.get("dosage_form"),
                              data.get("manufacturer"), data.get("pack_size"))
    exists = db.scalar(select(Medicine.id).where(Medicine.tenant_id == tenant_id, Medicine.dedupe_key == key,
                                                 Medicine.deleted_at.is_(None)))
    if exists:
        raise HTTPException(409, detail={"code": "duplicate_medicine",
                                         "message": "This medicine (same name, strength, form, maker) already exists",
                                         "existing_id": str(exists)})
    # a soft-deleted row with the same key is revived rather than violating the unique constraint
    dead = db.scalars(select(Medicine).where(Medicine.tenant_id == tenant_id, Medicine.dedupe_key == key)).first()
    if dead:
        for k, v in data.items():
            setattr(dead, k, v)
        dead.deleted_at = None
        m = dead
        inv = db.scalars(select(OperationalInventory).where(OperationalInventory.medicine_id == m.id)).first()
        inv.quantity, inv.low_stock_threshold, inv.status_override = qty, thr, override
        inv.version += 1
        inv.last_modified_by = user_id
    else:
        m = Medicine(tenant_id=tenant_id, dedupe_key=key, **data)
        db.add(m)
        db.flush()
        db.add(OperationalInventory(tenant_id=tenant_id, medicine_id=m.id, quantity=qty, low_stock_threshold=thr,
                                    status_override=override, last_modified_by=user_id))
    db.flush()
    db.refresh(m)
    return m


def list_inventory(db: Session, tenant_id, *, q: str | None, status: str | None, manufacturer: str | None,
                   page: int, page_size: int, sort: str) -> tuple[list[InventoryItemOut], int]:
    base = (select(Medicine).join(OperationalInventory, OperationalInventory.medicine_id == Medicine.id)
            .where(Medicine.tenant_id == tenant_id, Medicine.deleted_at.is_(None)))
    if q:
        like = f"%{q.lower()}%"
        base = base.where(or_(func.lower(Medicine.name).like(like), func.lower(Medicine.brand_name).like(like),
                              func.lower(Medicine.generic_name).like(like), func.lower(Medicine.composition).like(like),
                              Medicine.barcode == q))
    if manufacturer:
        base = base.where(func.lower(Medicine.manufacturer).like(f"%{manufacturer.lower()}%"))
    if status == "out_of_stock":
        base = base.where(or_(OperationalInventory.status_override == "out_of_stock",
                              (OperationalInventory.status_override.is_(None)) & (OperationalInventory.quantity <= 0)))
    elif status == "available":
        base = base.where(or_(OperationalInventory.status_override.in_(["available", "low_stock"]),
                              (OperationalInventory.status_override.is_(None)) & (OperationalInventory.quantity > 0)))
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    order = {"name": Medicine.name, "-name": Medicine.name.desc(), "quantity": OperationalInventory.quantity,
             "-quantity": OperationalInventory.quantity.desc(),
             "-updated": OperationalInventory.last_modified_at.desc()}.get(sort, Medicine.name)
    rows = db.scalars(base.options(selectinload(Medicine.inventory)).order_by(order)
                      .offset((page - 1) * page_size).limit(page_size)).all()
    ids = [m.id for m in rows]
    expiries = dict(db.execute(
        select(MedicineBatch.medicine_id, func.min(MedicineBatch.expiry_date))
        .where(MedicineBatch.tenant_id == tenant_id, MedicineBatch.medicine_id.in_(ids),
               MedicineBatch.deleted_at.is_(None), MedicineBatch.quantity > 0)
        .group_by(MedicineBatch.medicine_id)).all()) if ids else {}
    return [to_item(m, expiries.get(m.id)) for m in rows], total


def recompute_quantity_from_batches(db: Session, inv: OperationalInventory) -> None:
    total = db.scalar(select(func.coalesce(func.sum(MedicineBatch.quantity), 0)).where(
        MedicineBatch.medicine_id == inv.medicine_id, MedicineBatch.tenant_id == inv.tenant_id,
        MedicineBatch.deleted_at.is_(None)))
    inv.quantity = int(total)
    inv.version += 1
