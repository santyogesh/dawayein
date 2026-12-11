"""Regulatory configuration.

Nothing regulatory is hard-coded in the frontends. They read the current config from
GET /api/v1/public/regulatory-config, and the backend validates against it.

Classification of every field:
  reported_mandatory  - listed by several reports of UP FSDA circular FSDA/OC/2026-27/3208
                        (NOT verified against the original order; see docs/compliance)
  platform_required   - the platform needs it
  optional            - business information
  reported_unconfirmed - reported by a single source; shown publicly, warns (never blocks) when missing
  confidential        - never exposed publicly
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import RegulatoryConfig

# Every rule carries where it comes from. "confidence" values:
#   order_reported   - the circular's content as described by several independent news reports
#                      (ETV Bharat, The Statesman, Amar Ujala district reports, trade press). The order
#                      text itself has NOT been seen.
#   single_source    - reported by one outlet or seen only on a pharmacy's own disclosure page / vendor guide
#   platform         - Dawayein's own requirement, not a regulatory one
DEFAULT_UP_CONFIG: dict = {
    "region": "UP",
    "source": {
        "reference": "FSDA/OC/2026-27/3208",
        "order_date": "2026-10-01",
        "district_follow_up_date": "2026-10-06",
        "effective_from": "2026-11-01",
        "issued_by": "Commissioner, Food Safety and Drug Administration, Uttar Pradesh",
        "legal_basis_reported": "Drugs (Prices Control) Order, 2013; inspections under the Drugs and Cosmetics Act, 1940",
        "other_references_seen": ["FSDA/26-27/838 dated 01.10.2026 (cited on one pharmacy's own disclosure page)"],
        "verified_against_original": False,
        "note": "Requirements are taken from news reports and district notices, not the order text. "
                "Confirm with your Drug Inspector / Assistant Commissioner (Drugs).",
    },
    "stock_update_interval_days": 7,
    "due_warning_days": 2,
    # Platform switch: show medicine prices on public pages at all. Off by default (owner decision, Dec 2026).
    # While off, hospital pharmacies get a warning because PTR/PTC disclosure is reported for them.
    "public_prices_enabled": False,
    "pharmacy_fields": {
        "name": "reported_mandatory",
        "licence_number": "reported_mandatory",
        "licence_holder_name": "reported_mandatory",
        "licence_holder_address": "reported_mandatory",
        "address_line": "reported_mandatory",
        "licence_form": "reported_unconfirmed",       # Form 20 / 21 (single source)
        "licence_valid_until": "reported_unconfirmed",  # validity (single source)
        "licence_issuing_authority": "reported_unconfirmed",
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
        "pharmacy_council": "reported_unconfirmed",
        "qualification": "reported_unconfirmed",
        "registration_valid_until": "optional",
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
        # Reported: pharmacies inside hospital premises or serving in-patients must publish, for medicines
        # AND medical devices, manufacturer, brand, generic name, PTR (purchase rate) and PTC (price to patient).
        "applies_to": ["hospital"],
        "fields": ["ptr", "ptc"],
        "identity_fields": ["manufacturer", "brand_name", "generic_name"],
        "covers": ["medicines", "medical_devices"],
        "confidence": "order_reported",
        "verified_against_original": False,
    },
    "confidential_fields": [
        "purchase_price", "supplier_name", "purchase_invoice_ref", "batch_quantity",
        "aadhaar", "identity_documents", "internal_notes",
    ],
    "document_requirements": {
        "licence": {"required": True, "expiry_tracked": True},
        "pharmacist_registration": {"required": True, "expiry_tracked": True},
    },
    "counter_display": {
        "url": True,                     # website address prominently at the counter (order_reported)
        "qr_code": True,                 # QR / app access to the website (order_reported)
        "qr_on_bills": "single_source",  # QR on bills: one report only
        "manufacturer_price_list": True, # DPCO 2013 price list displayed where anyone can see it (order_reported)
    },
    # Rules shown to owners and admins as a checklist. "check" says how Dawayein can test it.
    "rules": [
        {"id": "public_website", "text": "Publish a public website anyone can open without logging in",
         "applies_to": "all", "confidence": "order_reported", "check": "auto"},
        {"id": "licence_details", "text": "Show pharmacy name, drug licence number, licence holder name and address",
         "applies_to": "all", "confidence": "order_reported", "check": "auto"},
        {"id": "premises_address", "text": "Show the address of the licensed premises",
         "applies_to": "all", "confidence": "order_reported", "check": "auto"},
        {"id": "licence_form_validity", "text": "Show licence form (20/21), validity and issuing authority",
         "applies_to": "all", "confidence": "single_source", "check": "auto"},
        {"id": "pharmacist_details", "text": "Show the appointed pharmacist's name, registration number and photo",
         "applies_to": "all", "confidence": "order_reported", "check": "auto"},
        {"id": "weekly_stock", "text": "Publish stock information and update it every week",
         "applies_to": "all", "confidence": "order_reported", "check": "auto"},
        {"id": "counter_url_qr", "text": "Display the website address and a QR code prominently at the counter",
         "applies_to": "all", "confidence": "order_reported", "check": "manual"},
        {"id": "price_list_display", "text": "Display the manufacturers' price list (DPCO 2013) where customers can see it",
         "applies_to": "all", "confidence": "order_reported", "check": "manual"},
        {"id": "qr_on_bills", "text": "Print the QR code on bills",
         "applies_to": "all", "confidence": "single_source", "check": "manual"},
        {"id": "ptr_ptc", "text": "Publish PTR and PTC with manufacturer, brand and generic name, for medicines and medical devices",
         "applies_to": "hospital", "confidence": "order_reported", "check": "auto"},
        {"id": "records_on_request", "text": "Produce purchase invoices, sale bills and stock reconciliation when a Drug Inspector asks (notices give 3 to 7 days)",
         "applies_to": "all", "confidence": "single_source", "check": "manual"},
    ],
}


def merged_with_defaults(cfg: dict) -> dict:
    """Older stored configs lack newer keys. Fill them from the defaults without overriding admin edits."""
    out = dict(cfg)
    for k, v in DEFAULT_UP_CONFIG.items():
        if k not in out:
            out[k] = v
        elif isinstance(v, dict) and isinstance(out[k], dict):
            out[k] = {**v, **out[k]}
    return out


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
    """Price fields that may be shown publicly. Empty while the platform price switch is off."""
    if not cfg.get("public_prices_enabled", False):
        return set()
    fields = {"mrp"} if cfg.get("public_inventory_fields", {}).get("mrp") else set()
    pt = cfg.get("price_transparency", {})
    if tenant_category in pt.get("applies_to", []):
        fields |= set(pt.get("fields", []))
        if "ptc" in fields:
            fields.add("mrp")
    return fields
