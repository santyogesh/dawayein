"""Regulatory configuration.

Nothing regulatory is hard-coded in the frontends. They read the current config from
GET /api/v1/public/regulatory-config, and the backend validates against it.

Classification of every field:
  reported_mandatory  - listed by several reports of UP FSDA circular FSDA/OC/2026-27/3208
                        (NOT verified against the original order; see docs/compliance)
  platform_required   - the platform needs it
  optional            - business information
  confidential        - never exposed publicly
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import RegulatoryConfig

DEFAULT_UP_CONFIG: dict = {
    "region": "UP",
    "source": {
        "reference": "FSDA/OC/2026-27/3208 (as reported)",
        "verified_against_original": False,
        "note": "Requirements are taken from news and trade reports. Confirm with the original circular.",
    },
    "stock_update_interval_days": 7,
    "due_warning_days": 2,
    "pharmacy_fields": {
        "name": "reported_mandatory",
        "licence_number": "reported_mandatory",
        "licence_holder_name": "reported_mandatory",
        "licence_holder_address": "reported_mandatory",
        "address_line": "reported_mandatory",
        "phone": "platform_required",
        "business_hours": "optional",
        "logo": "optional",
        "gstin": "optional",
        "whatsapp": "optional",
    },
    "pharmacist_fields": {
        "full_name": "reported_mandatory",
        "registration_number": "reported_mandatory",
        "photo": "reported_mandatory",
        "pharmacy_council": "platform_required",
        "qualification": "optional",
    },
    "public_inventory_fields": {
        "name": "reported_mandatory",
        "availability": "reported_mandatory",
        "brand_name": "platform_required",
        "generic_name": "platform_required",
        "manufacturer": "platform_required",
        "composition": "optional",
        "strength": "optional",
        "dosage_form": "optional",
        "pack_size": "optional",
        "mrp": "optional",
    },
    "price_transparency": {
        # Reported: hospital pharmacies / in-patient pharmacies must show PTR and PTC.
        "applies_to": ["hospital"],
        "fields": ["ptr", "mrp"],
        "verified_against_original": False,
    },
    "confidential_fields": [
        "purchase_price", "supplier_name", "purchase_invoice_ref", "batch_quantity",
        "aadhaar", "identity_documents", "internal_notes",
    ],
    "document_requirements": {
        "licence": {"required": True, "expiry_tracked": True},
        "pharmacist_registration": {"required": True, "expiry_tracked": False},
    },
    "counter_display": {"url": True, "qr_code": True},
}


def current_config(db: Session, region: str = "UP") -> RegulatoryConfig:
    row = db.scalars(
        select(RegulatoryConfig).where(RegulatoryConfig.region == region).order_by(RegulatoryConfig.version.desc()).limit(1)
    ).first()
    if row is None:
        row = RegulatoryConfig(region=region, version=1, config=DEFAULT_UP_CONFIG,
                               change_note="Initial defaults from reported UP FSDA requirements (unverified)")
        db.add(row)
        db.commit()
    return row


def new_version(db: Session, config: dict, note: str, user_id, region: str = "UP") -> RegulatoryConfig:
    cur = current_config(db, region)
    row = RegulatoryConfig(region=region, version=cur.version + 1, config=config, change_note=note, created_by=user_id)
    db.add(row)
    db.commit()
    return row


def public_price_fields(cfg: dict, tenant_category: str) -> set[str]:
    fields = {"mrp"} if cfg["public_inventory_fields"].get("mrp") else set()
    pt = cfg.get("price_transparency", {})
    if tenant_category in pt.get("applies_to", []):
        fields |= set(pt.get("fields", []))
    return fields
