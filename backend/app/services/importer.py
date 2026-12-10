"""Bulk stock import: parse -> map columns -> validate -> detect duplicates -> preview -> owner confirms -> apply.

Nothing is written to operational inventory until the owner confirms (POST .../confirm).
"""
import csv
import io
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Medicine, MedicineBatch, OperationalInventory, StockImport, StockImportError, utcnow
from .common import medicine_dedupe_key, norm
from .inventory import recompute_quantity_from_batches

FIELDS = ["name", "brand_name", "generic_name", "composition", "strength", "dosage_form", "pack_size",
          "manufacturer", "barcode", "schedule", "mrp", "selling_price", "ptr", "quantity", "availability",
          "batch_number", "expiry_date", "purchase_price", "supplier_name"]

SYNONYMS = {
    "name": ["name", "medicine", "medicine name", "item", "item name", "product", "product name", "dawa"],
    "brand_name": ["brand", "brand name"],
    "generic_name": ["generic", "generic name", "salt"],
    "composition": ["composition", "salt composition", "content", "contents"],
    "strength": ["strength", "potency"],
    "dosage_form": ["form", "dosage form", "type"],
    "pack_size": ["pack", "pack size", "packing", "unit"],
    "manufacturer": ["manufacturer", "company", "mfr", "mfg", "maker", "marketer"],
    "barcode": ["barcode", "ean", "gtin"],
    "schedule": ["schedule"],
    "mrp": ["mrp", "m.r.p", "m.r.p.", "max retail price"],
    "selling_price": ["selling price", "sale price", "rate", "price"],
    "ptr": ["ptr", "price to retailer"],
    "quantity": ["qty", "quantity", "stock", "closing stock", "balance"],
    "availability": ["availability", "status", "in stock"],
    "batch_number": ["batch", "batch no", "batch number", "batch no."],
    "expiry_date": ["expiry", "exp", "expiry date", "exp date", "exp."],
    "purchase_price": ["purchase price", "cost", "cost price", "purchase rate"],
    "supplier_name": ["supplier", "supplier name", "distributor", "party"],
}

TEMPLATE_HEADER = ["name", "brand_name", "generic_name", "composition", "strength", "dosage_form", "pack_size",
                   "manufacturer", "mrp", "selling_price", "quantity", "availability", "batch_number", "expiry_date",
                   "purchase_price", "supplier_name", "barcode"]
TEMPLATE_EXAMPLE = ["Dolo 650", "Dolo", "Paracetamol", "Paracetamol 650 mg", "650 mg", "Tablet", "15 tablets",
                    "Micro Labs Ltd", "33.60", "33.60", "120", "", "DL4521", "2027-08", "", "", ""]


class ImportParseError(Exception):
    pass


def read_table(filename: str, data: bytes) -> list[list[str]]:
    name = filename.lower()
    if name.endswith(".xlsx"):
        from openpyxl import load_workbook

        try:
            wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        except Exception as e:
            raise ImportParseError(f"Could not read Excel file: {e}")
        ws = wb.worksheets[0]
        rows = [["" if c is None else (c.strftime("%Y-%m-%d") if isinstance(c, (date, datetime)) else str(c))
                 for c in r] for r in ws.iter_rows(values_only=True)]
    elif name.endswith(".csv") or name.endswith(".txt"):
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("latin-1")
        rows = list(csv.reader(io.StringIO(text)))
    else:
        raise ImportParseError("Upload a .csv or .xlsx file")
    rows = [r for r in rows if any(str(c).strip() for c in r)]
    if len(rows) < 2:
        raise ImportParseError("The file has no data rows")
    if len(rows) > 20001:
        raise ImportParseError("Max 20,000 rows per import")
    return rows


def auto_map(header: list[str]) -> dict[str, int]:
    mapping = {}
    for idx, h in enumerate(header):
        h2 = norm(h).replace("_", " ")
        for field, syns in SYNONYMS.items():
            if field not in mapping and (h2 == field.replace("_", " ") or h2 in syns):
                mapping[field] = idx
                break
    return mapping


def _dec(v: str) -> Decimal | None:
    v = (v or "").replace("₹", "").replace(",", "").strip()
    if not v:
        return None
    d = Decimal(v)
    if d < 0:
        raise InvalidOperation
    return d.quantize(Decimal("0.01"))


def _date(v: str) -> date | None:
    v = (v or "").strip()
    if not v:
        return None
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y-%m", "%m/%Y", "%m-%Y", "%b-%Y", "%b %Y", "%m/%y"):
        try:
            d = datetime.strptime(v.split(" 00:00")[0], fmt).date()
            return d
        except ValueError:
            continue
    raise ValueError(v)


def validate(db: Session, tenant_id, rows: list[list[str]], mapping: dict[str, int]):
    if "name" not in mapping:
        raise ImportParseError("Could not find a 'name' column. Map it manually.")
    existing = dict(db.execute(select(Medicine.dedupe_key, Medicine.id).where(
        Medicine.tenant_id == tenant_id, Medicine.deleted_at.is_(None))).all())
    seen: dict[str, int] = {}
    parsed, errors = [], []
    dup = 0
    for i, raw in enumerate(rows[1:], start=2):
        def g(f):
            idx = mapping.get(f)
            return str(raw[idx]).strip() if idx is not None and idx < len(raw) and raw[idx] is not None else ""

        rec: dict = {f: g(f) or None for f in FIELDS}
        row_errors = []
        if not rec["name"]:
            row_errors.append(("name", "Medicine name is empty"))
        for f in ("mrp", "selling_price", "ptr", "purchase_price"):
            try:
                v = _dec(g(f))
                rec[f] = str(v) if v is not None else None
            except (InvalidOperation, ValueError):
                row_errors.append((f, f"'{g(f)}' is not a valid price"))
        q = g("quantity")
        if q:
            try:
                qf = float(q)
                if qf < 0 or qf != int(qf):
                    raise ValueError
                rec["quantity"] = int(qf)
            except ValueError:
                row_errors.append(("quantity", f"'{q}' is not a whole number"))
        else:
            rec["quantity"] = None
        try:
            ed = _date(g("expiry_date"))
            rec["expiry_date"] = ed.isoformat() if ed else None
            if ed and ed < date.today():
                errors.append({"row_number": i, "field": "expiry_date", "message": "Batch already expired",
                               "severity": "warning"})
        except ValueError:
            row_errors.append(("expiry_date", f"'{g('expiry_date')}' is not a date (use YYYY-MM-DD or MM/YYYY)"))
        av = norm(g("availability"))
        if av:
            mp = {"yes": "available", "available": "available", "in stock": "available", "y": "available",
                  "no": "out_of_stock", "n": "out_of_stock", "out of stock": "out_of_stock", "out_of_stock": "out_of_stock",
                  "low": "low_stock", "low stock": "low_stock", "low_stock": "low_stock"}
            if av not in mp:
                row_errors.append(("availability", f"'{g('availability')}' should be available / low_stock / out_of_stock"))
            rec["availability"] = mp.get(av)
        if rec["mrp"] and rec["selling_price"] and Decimal(rec["selling_price"]) > Decimal(rec["mrp"]):
            row_errors.append(("selling_price", "Selling price is above MRP"))
        if rec["name"]:
            key = medicine_dedupe_key(rec["name"], rec["strength"], rec["dosage_form"], rec["manufacturer"], rec["pack_size"])
            bkey = key + "#" + (rec["batch_number"] or "")
            if bkey in seen:
                dup += 1
                row_errors.append(("name", f"Duplicate of row {seen[bkey]}"))
            else:
                seen[bkey] = i
            rec["dedupe_key"] = key
            rec["action"] = "update" if key in existing else "create"
        for f, msg in row_errors:
            errors.append({"row_number": i, "field": f, "message": msg, "severity": "error"})
        rec["row_number"] = i
        rec["valid"] = not row_errors
        parsed.append(rec)
    return parsed, errors, dup


def create_import(db: Session, tenant_id, user_id, filename: str, data: bytes, sha: str,
                  mapping_override: dict[str, int] | None) -> StockImport:
    rows = read_table(filename, data)
    mapping = mapping_override or auto_map(rows[0])
    parsed, errors, dup = validate(db, tenant_id, rows, mapping)
    valid = [r for r in parsed if r["valid"]]
    creates = {r["dedupe_key"] for r in valid if r["action"] == "create"}
    updates = {r["dedupe_key"] for r in valid if r["action"] == "update"}
    imp = StockImport(
        tenant_id=tenant_id, uploaded_by=user_id, filename=filename[:255], file_sha256=sha, status="validated",
        column_mapping={"header": rows[0], "mapping": mapping}, total_rows=len(parsed), valid_rows=len(valid),
        error_rows=len(parsed) - len(valid), duplicate_rows=dup, to_create=len(creates), to_update=len(updates),
        parsed_rows=parsed,
    )
    if not valid:
        imp.status = "failed"
    db.add(imp)
    db.flush()
    for e in errors[:2000]:
        db.add(StockImportError(import_id=imp.id, tenant_id=tenant_id, **e))
    db.commit()
    return imp


def apply_import(db: Session, imp: StockImport, user_id) -> dict:
    """Single transaction: all valid rows apply, or none do."""
    created = updated = 0
    for r in imp.parsed_rows:
        if not r["valid"]:
            continue
        m = db.scalars(select(Medicine).where(Medicine.tenant_id == imp.tenant_id,
                                              Medicine.dedupe_key == r["dedupe_key"])).first()
        attrs = {f: r.get(f) for f in ("name", "brand_name", "generic_name", "composition", "strength", "dosage_form",
                                       "pack_size", "manufacturer", "barcode", "schedule")}
        prices = {f: Decimal(r[f]) if r.get(f) else None for f in ("mrp", "selling_price", "ptr")}
        if m is None:
            m = Medicine(tenant_id=imp.tenant_id, dedupe_key=r["dedupe_key"], **attrs, **prices)
            db.add(m)
            db.flush()
            inv = OperationalInventory(tenant_id=imp.tenant_id, medicine_id=m.id, quantity=0, last_modified_by=user_id)
            db.add(inv)
            created += 1
        else:
            for k, v in {**attrs, **prices}.items():
                if v not in (None, ""):
                    setattr(m, k, v)
            m.deleted_at = None
            inv = db.scalars(select(OperationalInventory).where(OperationalInventory.medicine_id == m.id)).first()
            updated += 1
        db.flush()
        if r.get("batch_number"):
            b = db.scalars(select(MedicineBatch).where(MedicineBatch.tenant_id == imp.tenant_id,
                                                       MedicineBatch.medicine_id == m.id,
                                                       MedicineBatch.batch_number == r["batch_number"])).first()
            if b is None:
                b = MedicineBatch(tenant_id=imp.tenant_id, medicine_id=m.id, batch_number=r["batch_number"])
                db.add(b)
            b.quantity = r["quantity"] or 0
            b.expiry_date = date.fromisoformat(r["expiry_date"]) if r.get("expiry_date") else None
            b.purchase_price = Decimal(r["purchase_price"]) if r.get("purchase_price") else None
            b.supplier_name = r.get("supplier_name")
            b.deleted_at = None
            db.flush()
            recompute_quantity_from_batches(db, inv)
        elif r.get("quantity") is not None:
            inv.quantity = r["quantity"]
            inv.version += 1
        if r.get("availability"):
            inv.status_override = r["availability"]
        inv.last_modified_by = user_id
        inv.last_modified_at = utcnow()
    imp.status = "applied"
    imp.applied_at = utcnow()
    imp.applied_by = user_id
    return {"created": created, "updated": updated}
