"""Per-pharmacy checklist against the reported UP FSDA rules (regulatory config "rules").

Statuses: met | missing | warning | manual (Dawayein cannot check it) | not_applicable.
This is a self-check aid. It never certifies compliance.
"""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..freshness import freshness
from ..models import Medicine, Tenant
from ..regulatory import current_config, merged_with_defaults
from .publishing import latest_publication, readiness

_GROUPS = {
    "licence_details": {"missing_name", "missing_licence_number", "missing_licence_holder_name",
                        "missing_licence_holder_address"},
    "premises_address": {"missing_address_line"},
    "licence_form_validity": {"missing_licence_form", "missing_licence_valid_until",
                              "missing_licence_issuing_authority", "licence_expired"},
    "pharmacist_details": {"missing_pharmacist", "missing_pharmacist_full_name",
                           "missing_pharmacist_registration_number", "missing_pharmacist_photo",
                           "missing_pharmacist_pharmacy_council", "missing_pharmacist_qualification",
                           "pharmacist_registration_expired"},
}
_HARD = {"missing_pharmacist", "missing_pharmacist_full_name", "missing_pharmacist_registration_number",
         "missing_pharmacist_photo"}

MANUAL_HINTS = {
    "counter_url_qr": "Print the counter poster (Dashboard > QR) and keep it at the billing counter.",
    "price_list_display": "Keep the manufacturers' price lists where customers can see them.",
    "qr_on_bills": "Add the QR image to your billing software's bill template.",
    "records_on_request": "Keep purchase invoices, sale bills and a stock reconciliation ready.",
}


def checklist(db: Session, tenant: Tenant) -> dict:
    cfg = merged_with_defaults(current_config(db).config)
    issues = readiness(db, tenant, cfg)
    by_code = {i["code"]: i for i in issues}
    pub = latest_publication(db, tenant.id)
    fresh = freshness(pub.published_at if pub else None, cfg)
    out = []
    for rule in cfg.get("rules", []):
        rid = rule["id"]
        item = {**rule, "status": "met", "details": []}
        if rule.get("applies_to") not in (None, "all") and rule["applies_to"] != tenant.category:
            item["status"] = "not_applicable"
        elif rule.get("check") == "manual":
            item["status"] = "manual"
            item["details"] = [MANUAL_HINTS.get(rid, "Check this yourself.")]
        elif rid == "public_website":
            if tenant.status != "active":
                item["status"] = "missing"
                item["details"] = ["Your page goes public after Dawayein approves the pharmacy."]
        elif rid in _GROUPS:
            hit = [by_code[c] for c in _GROUPS[rid] if c in by_code]
            if hit:
                hard = any(h["blocking"] or h["code"] in _HARD for h in hit)
                item["status"] = "missing" if hard and rule["confidence"] == "order_reported" else "warning"
                item["details"] = [h["message"] for h in hit]
        elif rid == "weekly_stock":
            if fresh["status"] in ("never", "overdue"):
                item["status"] = "missing"
                item["details"] = ["No stock list published yet." if fresh["status"] == "never"
                                   else f"Stock list is overdue by {fresh['overdue_by_days']} day(s)."]
        elif rid == "ptr_ptc":
            if not cfg.get("public_prices_enabled", False):
                item["status"] = "missing"
                item["details"] = ["Public prices are switched off on Dawayein, so PTR/PTC are not shown."]
            else:
                no_ptr = db.scalar(select(func.count()).select_from(Medicine).where(
                    Medicine.tenant_id == tenant.id, Medicine.deleted_at.is_(None), Medicine.ptr.is_(None)))
                if no_ptr:
                    item["status"] = "warning"
                    item["details"] = [f"{no_ptr} medicine(s) have no PTR entered."]
        out.append(item)
    counts = {s: sum(1 for r in out if r["status"] == s)
              for s in ("met", "missing", "warning", "manual", "not_applicable")}
    return {"tenant_category": tenant.category, "rules": out, "summary": counts,
            "stock_freshness": fresh, "source": cfg["source"],
            "disclaimer": "Based on news reports of the UP FSDA circular, not the order text. "
                          "This checklist does not certify compliance."}
