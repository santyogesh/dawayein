"""Seed the Sant Medical demo tenant and a platform super-admin.

    python -m app.seed_demo            # idempotent
    python -m app.seed_demo --publish  # also publish a stock snapshot as the demo owner

All demo identifiers are marked DEMO. The licence number is randomly generated and is NOT a real licence.
"""
import argparse
import random
import uuid
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select

from .db import SessionLocal
from .models import (Medicine, MedicineBatch, OperationalInventory, Pharmacist, Pharmacy, PharmacyLicence, Subscription,
                     Tenant, User, UserTenantRole)
import os

from .regulatory import current_config
from .security import hash_secret
from .services.common import medicine_dedupe_key
from .services.publishing import confirmation_text, publish

DEMO_SLUG = "sant-medical"
DEMO_OWNER_MOBILE = "9000000001"   # demo login (OTP is echoed in development)
ADMIN_MOBILE = "9000000000"

# name, brand, generic, composition, strength, form, pack, manufacturer, MRP (indicative), qty
CATALOGUE = [
    ("Dolo 650", "Dolo", "Paracetamol", "Paracetamol 650 mg", "650 mg", "Tablet", "15 tablets", "Micro Labs Ltd", "33.60", 140),
    ("Crocin Advance", "Crocin", "Paracetamol", "Paracetamol 500 mg", "500 mg", "Tablet", "20 tablets", "Haleon India", "22.00", 60),
    ("Combiflam", "Combiflam", "Ibuprofen + Paracetamol", "Ibuprofen 400 mg + Paracetamol 325 mg", "400/325 mg", "Tablet", "20 tablets", "Sanofi India Ltd", "48.50", 45),
    ("Pan 40", "Pan", "Pantoprazole", "Pantoprazole 40 mg", "40 mg", "Tablet", "15 tablets", "Alkem Laboratories", "177.00", 80),
    ("Pan-D", "Pan", "Pantoprazole + Domperidone", "Pantoprazole 40 mg + Domperidone 30 mg SR", "40/30 mg", "Capsule", "15 capsules", "Alkem Laboratories", "236.00", 35),
    ("Omez 20", "Omez", "Omeprazole", "Omeprazole 20 mg", "20 mg", "Capsule", "20 capsules", "Dr. Reddy's Laboratories", "73.00", 40),
    ("Rantac 150", "Rantac", "Ranitidine", "Ranitidine 150 mg", "150 mg", "Tablet", "30 tablets", "J B Chemicals", "45.00", 0),
    ("Digene Gel Mint", "Digene", "Antacid", "Magnesium hydroxide + Aluminium hydroxide + Simethicone", "", "Gel", "200 ml", "Abbott India", "164.00", 18),
    ("Augmentin 625 Duo", "Augmentin", "Amoxicillin + Clavulanic acid", "Amoxicillin 500 mg + Clavulanic acid 125 mg", "625 mg", "Tablet", "10 tablets", "GSK Pharmaceuticals", "223.00", 25),
    ("Azithral 500", "Azithral", "Azithromycin", "Azithromycin 500 mg", "500 mg", "Tablet", "5 tablets", "Alembic Pharmaceuticals", "119.50", 30),
    ("Ciplox 500", "Ciplox", "Ciprofloxacin", "Ciprofloxacin 500 mg", "500 mg", "Tablet", "10 tablets", "Cipla Ltd", "54.00", 3),
    ("Metrogyl 400", "Metrogyl", "Metronidazole", "Metronidazole 400 mg", "400 mg", "Tablet", "15 tablets", "J B Chemicals", "24.00", 50),
    ("Telma 40", "Telma", "Telmisartan", "Telmisartan 40 mg", "40 mg", "Tablet", "30 tablets", "Glenmark Pharmaceuticals", "232.00", 60),
    ("Amlokind 5", "Amlokind", "Amlodipine", "Amlodipine 5 mg", "5 mg", "Tablet", "30 tablets", "Mankind Pharma", "45.00", 70),
    ("Ecosprin 75", "Ecosprin", "Aspirin", "Aspirin 75 mg", "75 mg", "Tablet", "14 tablets", "USV Pvt Ltd", "5.20", 200),
    ("Atorva 10", "Atorva", "Atorvastatin", "Atorvastatin 10 mg", "10 mg", "Tablet", "15 tablets", "Zydus Lifesciences", "98.00", 55),
    ("Glycomet 500", "Glycomet", "Metformin", "Metformin 500 mg", "500 mg", "Tablet", "20 tablets", "USV Pvt Ltd", "22.50", 120),
    ("Glycomet GP 1", "Glycomet GP", "Glimepiride + Metformin", "Glimepiride 1 mg + Metformin 500 mg", "1/500 mg", "Tablet", "15 tablets", "USV Pvt Ltd", "88.00", 0),
    ("Istamet 50/500", "Istamet", "Sitagliptin + Metformin", "Sitagliptin 50 mg + Metformin 500 mg", "50/500 mg", "Tablet", "15 tablets", "Sun Pharmaceutical", "240.00", 12),
    ("Thyronorm 50", "Thyronorm", "Levothyroxine", "Levothyroxine 50 mcg", "50 mcg", "Tablet", "120 tablets", "Abbott India", "220.00", 22),
    ("Montair LC", "Montair", "Montelukast + Levocetirizine", "Montelukast 10 mg + Levocetirizine 5 mg", "10/5 mg", "Tablet", "10 tablets", "Cipla Ltd", "195.00", 28),
    ("Allegra 120", "Allegra", "Fexofenadine", "Fexofenadine 120 mg", "120 mg", "Tablet", "10 tablets", "Sanofi India Ltd", "221.00", 15),
    ("Cetzine", "Cetzine", "Cetirizine", "Cetirizine 10 mg", "10 mg", "Tablet", "10 tablets", "Haleon India", "21.00", 90),
    ("Ascoril LS Syrup", "Ascoril", "Ambroxol + Levosalbutamol + Guaiphenesin", "Ambroxol 30 mg + Levosalbutamol 1 mg + Guaiphenesin 50 mg / 5 ml", "", "Syrup", "100 ml", "Glenmark Pharmaceuticals", "118.00", 20),
    ("Sinarest", "Sinarest", "Paracetamol + Phenylephrine + Chlorpheniramine", "Paracetamol 500 mg + Phenylephrine 10 mg + Chlorpheniramine 2 mg", "", "Tablet", "10 tablets", "Centaur Pharmaceuticals", "50.00", 40),
    ("Meftal Spas", "Meftal", "Mefenamic acid + Dicyclomine", "Mefenamic acid 250 mg + Dicyclomine 10 mg", "250/10 mg", "Tablet", "10 tablets", "Blue Cross Laboratories", "48.00", 33),
    ("Shelcal 500", "Shelcal", "Calcium + Vitamin D3", "Calcium carbonate 1250 mg + Vitamin D3 250 IU", "500 mg", "Tablet", "15 tablets", "Torrent Pharmaceuticals", "125.00", 48),
    ("Becosules", "Becosules", "B-complex + Vitamin C", "Vitamin B-complex with Vitamin C", "", "Capsule", "20 capsules", "Pfizer Ltd", "52.00", 65),
    ("Zincovit", "Zincovit", "Multivitamin + Zinc", "Multivitamin, multimineral with zinc", "", "Tablet", "15 tablets", "Apex Laboratories", "110.00", 4),
    ("Electral ORS", "Electral", "Oral rehydration salts", "WHO ORS formula", "21.8 g", "Powder", "1 sachet", "FDC Ltd", "22.00", 150),
    ("Liv 52", "Liv 52", "Herbal (Ayurvedic)", "Himsra, Kasani and other herbs", "", "Tablet", "100 tablets", "Himalaya Wellness", "190.00", 14),
    ("Volini Gel", "Volini", "Diclofenac topical", "Diclofenac diethylamine + Methyl salicylate + Menthol + Linseed oil", "", "Gel", "30 g", "Sun Pharmaceutical", "140.00", 26),
    ("Betadine 5% Ointment", "Betadine", "Povidone-iodine", "Povidone-iodine 5% w/w", "5%", "Ointment", "20 g", "Win-Medicare", "129.00", 17),
    ("Soframycin Cream", "Soframycin", "Framycetin", "Framycetin sulphate 1% w/w", "1%", "Cream", "30 g", "Sanofi India Ltd", "92.00", 0),
    ("Otrivin Adult Nasal Spray", "Otrivin", "Xylometazoline", "Xylometazoline 0.1% w/v", "0.1%", "Nasal spray", "10 ml", "Haleon India", "118.00", 11),
    ("Cremaffin Plus", "Cremaffin", "Liquid paraffin + Milk of magnesia + Sodium picosulfate", "Liquid paraffin + Milk of magnesia + Sodium picosulfate", "", "Syrup", "225 ml", "Abbott India", "245.00", 9),
    ("Ondem 4", "Ondem", "Ondansetron", "Ondansetron 4 mg", "4 mg", "Tablet", "10 tablets", "Alkem Laboratories", "62.00", 36),
    ("Calpol 250 Suspension", "Calpol", "Paracetamol (paediatric)", "Paracetamol 250 mg / 5 ml", "250 mg/5 ml", "Suspension", "60 ml", "Haleon India", "43.00", 24),
    ("Neurobion Forte", "Neurobion", "Vitamin B1 + B6 + B12", "Thiamine + Pyridoxine + Cyanocobalamin", "", "Tablet", "30 tablets", "P&G Health", "41.00", 85),
    ("Dytor 10", "Dytor", "Torsemide", "Torsemide 10 mg", "10 mg", "Tablet", "15 tablets", "Cipla Ltd", "105.00", 2),
]


def ensure_user(db, mobile: str, name: str, admin: bool = False) -> User:
    u = db.scalars(select(User).where(User.mobile == mobile)).first()
    if u is None:
        u = User(mobile=mobile, full_name=name, is_super_admin=admin)
        db.add(u)
        db.flush()
    return u


def seed(publish_snapshot: bool = False) -> dict:
    rnd = random.Random(20261211)
    with SessionLocal() as db:
        current_config(db)
        ensure_user(db, ADMIN_MOBILE, "Dawayein Platform Admin", admin=True)
        owner = ensure_user(db, DEMO_OWNER_MOBILE, "Yogesh Sant")
        pw = os.environ.get("DAWAYEIN_DEMO_OWNER_PASSWORD")
        if pw and not owner.password_hash:
            owner.password_hash = hash_secret(pw)
        t = db.scalars(select(Tenant).where(Tenant.slug == DEMO_SLUG)).first()
        if t is None:
            t = Tenant(slug=DEMO_SLUG, status="active", category="retail")
            db.add(t)
            db.flush()
            db.add(Pharmacy(
                tenant_id=t.id, name="Sant Medical", licence_holder_name="Yogesh Sant",
                licence_holder_address="Atrauli, Aligarh, Uttar Pradesh 202280",
                address_line="Atrauli, Aligarh, Uttar Pradesh 202280", locality="Atrauli", district="Aligarh",
                pincode="202280", latitude=Decimal("28.029800"), longitude=Decimal("78.284800"),
                phone="9000000001", whatsapp="9000000001",
                business_hours={"mon": "08:30-21:30", "tue": "08:30-21:30", "wed": "08:30-21:30",
                                "thu": "08:30-21:30", "fri": "08:30-21:30", "sat": "08:30-21:30", "sun": "09:00-14:00"},
                is_demo=True, profile_verification="unverified"))
            lic_no = f"DEMO-UP-ALG-20B/21B-{rnd.randint(10000, 99999)}"
            db.add(PharmacyLicence(tenant_id=t.id, licence_number=lic_no, licence_form="20B/21B (retail)",
                                   issuing_authority="Licensing Authority (Drugs), Aligarh - DEMO",
                                   valid_from=date(2024, 4, 1), valid_until=date(2029, 3, 31),
                                   verification_status="unverified"))
            db.add(Pharmacist(tenant_id=t.id, full_name="Demo Pharmacist", registration_number="UPPC-DEMO-00000",
                              pharmacy_council="Uttar Pradesh State Pharmacy Council", qualification="D.Pharm",
                              is_primary=True, verification_status="unverified"))
            db.add(UserTenantRole(user_id=owner.id, tenant_id=t.id, role="owner"))
            db.add(Subscription(tenant_id=t.id, plan="trial", status="trialing",
                                current_period_end=date.today() + timedelta(days=30),
                                feature_limits={"max_medicines": 5000}))
            db.flush()
            for (name, brand, generic, comp, strength, form, pack, mfr, mrp, qty) in CATALOGUE:
                m = Medicine(tenant_id=t.id, name=name, brand_name=brand, generic_name=generic, composition=comp,
                             strength=strength or None, dosage_form=form, pack_size=pack, manufacturer=mfr,
                             mrp=Decimal(mrp), selling_price=Decimal(mrp),
                             dedupe_key=medicine_dedupe_key(name, strength or None, form, mfr, pack))
                db.add(m)
                db.flush()
                db.add(OperationalInventory(tenant_id=t.id, medicine_id=m.id, quantity=qty, low_stock_threshold=5,
                                            last_modified_by=owner.id))
                if qty:
                    db.add(MedicineBatch(
                        tenant_id=t.id, medicine_id=m.id, batch_number=f"B{rnd.randint(1000, 9999)}",
                        expiry_date=date.today() + timedelta(days=rnd.randint(90, 720)), quantity=qty,
                        purchase_price=(Decimal(mrp) * Decimal("0.72")).quantize(Decimal("0.01")),
                        supplier_name="Demo Distributor, Aligarh"))
            db.commit()
        out = {"tenant_id": str(t.id), "slug": t.slug, "owner_mobile": DEMO_OWNER_MOBILE, "admin_mobile": ADMIN_MOBILE}
        if publish_snapshot:
            pub, created = publish(db, t, owner, idempotency_key=f"seed-{uuid.uuid4().hex[:12]}",
                                   confirmation=confirmation_text(t), expected_hash=None, platform="web", ip=None)
            out["publication_version"] = pub.version
        return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--publish", action="store_true")
    print(seed(ap.parse_args().publish))
