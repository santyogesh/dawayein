"""Dawayein data model.

Tenancy: one tenant == one pharmacy. Every tenant-owned row carries `tenant_id` and every
authenticated query is filtered by the caller's tenant (see deps.py / repo helpers).

Inventory has two layers:
  * operational: medicines, medicine_batches, operational_inventory  (private, mutable)
  * published:   stock_publications, published_inventory             (public, immutable snapshots)
"""
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def uid() -> uuid.UUID:
    return uuid.uuid4()


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


TENANT_STATUS = ("pending_verification", "active", "rejected", "suspended")
ROLE = ("owner", "staff")
STOCK_STATUS = ("available", "low_stock", "out_of_stock")


# --------------------------------------------------------------------------- tenancy
class Tenant(Base, TimestampMixin):
    __tablename__ = "tenants"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uid)
    slug: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    status: Mapped[str] = mapped_column(Enum(*TENANT_STATUS, name="tenant_status"), default="pending_verification")
    category: Mapped[str] = mapped_column(String(30), default="retail")  # retail | hospital
    status_reason: Mapped[str | None] = mapped_column(Text)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    pharmacy: Mapped["Pharmacy"] = relationship(back_populates="tenant", uselist=False)


class TenantDomain(Base, TimestampMixin):
    __tablename__ = "tenant_domains"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    domain: Mapped[str] = mapped_column(String(255), unique=True)
    kind: Mapped[str] = mapped_column(String(20), default="custom")  # custom | subdomain
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class User(Base, TimestampMixin):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uid)
    mobile: Mapped[str] = mapped_column(String(15), unique=True, index=True)
    full_name: Mapped[str | None] = mapped_column(String(120))
    email: Mapped[str | None] = mapped_column(String(255))
    pin_hash: Mapped[str | None] = mapped_column(String(255))
    password_hash: Mapped[str | None] = mapped_column(String(255))
    is_super_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    mobile_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    roles: Mapped[list["UserTenantRole"]] = relationship(back_populates="user")


class UserTenantRole(Base, TimestampMixin):
    __tablename__ = "user_tenant_roles"
    __table_args__ = (UniqueConstraint("user_id", "tenant_id"),)
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uid)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(Enum(*ROLE, name="tenant_role"), default="owner")

    user: Mapped[User] = relationship(back_populates="roles")


class OtpCode(Base):
    __tablename__ = "otp_codes"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uid)
    mobile: Mapped[str] = mapped_column(String(15), index=True)
    code_hash: Mapped[str] = mapped_column(String(255))
    purpose: Mapped[str] = mapped_column(String(20), default="login")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuthSession(Base):
    """A refresh-token session. One per device; revoking ends that device's login."""

    __tablename__ = "auth_sessions"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uid)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    refresh_hash: Mapped[str] = mapped_column(String(128), unique=True)
    device_name: Mapped[str | None] = mapped_column(String(120))
    platform: Mapped[str | None] = mapped_column(String(20))  # android | web
    push_token: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_used_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# --------------------------------------------------------------------------- pharmacy profile
class Pharmacy(Base, TimestampMixin):
    __tablename__ = "pharmacies"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    licence_holder_name: Mapped[str | None] = mapped_column(String(160))
    licence_holder_address: Mapped[str | None] = mapped_column(Text)
    address_line: Mapped[str | None] = mapped_column(Text)
    locality: Mapped[str | None] = mapped_column(String(120))
    district: Mapped[str | None] = mapped_column(String(80), index=True)
    state: Mapped[str] = mapped_column(String(60), default="Uttar Pradesh")
    pincode: Mapped[str | None] = mapped_column(String(6))
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    phone: Mapped[str | None] = mapped_column(String(15))
    whatsapp: Mapped[str | None] = mapped_column(String(15))
    email: Mapped[str | None] = mapped_column(String(255))
    business_hours: Mapped[dict | None] = mapped_column(JSON)  # {"mon": "09:00-21:00", ...}
    logo_document_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("document_storage.id"))
    gstin: Mapped[str | None] = mapped_column(String(15))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    # sensitive profile edits (name, address, licence) flip this until an admin re-verifies
    profile_verification: Mapped[str] = mapped_column(String(20), default="unverified")
    # Public page look (Premium plan only): {"primary": "#0f766e", "accent": "#2563eb", "banner": "..."}
    theme: Mapped[dict | None] = mapped_column(JSON)

    tenant: Mapped[Tenant] = relationship(back_populates="pharmacy")


class Pharmacist(Base, TimestampMixin):
    __tablename__ = "pharmacists"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    full_name: Mapped[str] = mapped_column(String(160))
    registration_number: Mapped[str] = mapped_column(String(60))
    pharmacy_council: Mapped[str] = mapped_column(String(120), default="Uttar Pradesh State Pharmacy Council")
    qualification: Mapped[str | None] = mapped_column(String(60))
    photo_document_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("document_storage.id"))
    is_primary: Mapped[bool] = mapped_column(Boolean, default=True)
    # unverified | pending | verified | rejected. Only an admin can set "verified".
    verification_status: Mapped[str] = mapped_column(String(20), default="unverified")
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PharmacyLicence(Base, TimestampMixin):
    __tablename__ = "pharmacy_licences"
    __table_args__ = (UniqueConstraint("tenant_id", "licence_number"),)
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    licence_number: Mapped[str] = mapped_column(String(80), index=True)
    licence_form: Mapped[str | None] = mapped_column(String(30))  # e.g. "20B/21B"
    issuing_authority: Mapped[str | None] = mapped_column(String(160))
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_until: Mapped[date | None] = mapped_column(Date)
    document_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("document_storage.id"))
    verification_status: Mapped[str] = mapped_column(String(20), default="unverified")
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# --------------------------------------------------------------------------- operational inventory
class Medicine(Base, TimestampMixin):
    """A product in this pharmacy's catalogue (tenant scoped)."""

    __tablename__ = "medicines"
    __table_args__ = (
        UniqueConstraint("tenant_id", "dedupe_key", name="uq_medicine_tenant_dedupe"),
        Index("ix_medicines_tenant_name", "tenant_id", "name"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    brand_name: Mapped[str | None] = mapped_column(String(200))
    generic_name: Mapped[str | None] = mapped_column(String(200))
    composition: Mapped[str | None] = mapped_column(Text)
    strength: Mapped[str | None] = mapped_column(String(80))
    dosage_form: Mapped[str | None] = mapped_column(String(60))
    pack_size: Mapped[str | None] = mapped_column(String(60))
    manufacturer: Mapped[str | None] = mapped_column(String(200))
    barcode: Mapped[str | None] = mapped_column(String(64), index=True)
    schedule: Mapped[str | None] = mapped_column(String(10))  # H, H1, X, OTC...
    mrp: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    selling_price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    ptr: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))  # only public for hospital pharmacies if configured
    dedupe_key: Mapped[str] = mapped_column(String(400))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    inventory: Mapped["OperationalInventory"] = relationship(back_populates="medicine", uselist=False)
    batches: Mapped[list["MedicineBatch"]] = relationship(back_populates="medicine")


class MedicineBatch(Base, TimestampMixin):
    __tablename__ = "medicine_batches"
    __table_args__ = (UniqueConstraint("tenant_id", "medicine_id", "batch_number"),)
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    medicine_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("medicines.id", ondelete="CASCADE"), index=True)
    batch_number: Mapped[str] = mapped_column(String(60))
    expiry_date: Mapped[date | None] = mapped_column(Date)
    quantity: Mapped[int] = mapped_column(Integer, default=0)
    purchase_price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))  # CONFIDENTIAL
    supplier_name: Mapped[str | None] = mapped_column(String(200))  # CONFIDENTIAL
    purchase_invoice_ref: Mapped[str | None] = mapped_column(String(80))  # CONFIDENTIAL
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    medicine: Mapped[Medicine] = relationship(back_populates="batches")


class OperationalInventory(Base):
    __tablename__ = "operational_inventory"
    __table_args__ = (UniqueConstraint("tenant_id", "medicine_id"),)
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    medicine_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("medicines.id", ondelete="CASCADE"))
    quantity: Mapped[int] = mapped_column(Integer, default=0)
    low_stock_threshold: Mapped[int] = mapped_column(Integer, default=5)
    # explicit override; when null the status is derived from quantity
    status_override: Mapped[str | None] = mapped_column(Enum(*STOCK_STATUS, name="stock_status"))
    version: Mapped[int] = mapped_column(Integer, default=1)  # optimistic concurrency between web/android
    last_modified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    last_modified_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    medicine: Mapped[Medicine] = relationship(back_populates="inventory")

    @property
    def status(self) -> str:
        if self.status_override:
            return self.status_override
        if self.quantity <= 0:
            return "out_of_stock"
        if self.quantity <= self.low_stock_threshold:
            return "low_stock"
        return "available"


class StockImport(Base, TimestampMixin):
    __tablename__ = "stock_imports"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    uploaded_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    filename: Mapped[str] = mapped_column(String(255))
    file_sha256: Mapped[str] = mapped_column(String(64))
    # validated -> applied | failed | cancelled
    status: Mapped[str] = mapped_column(String(20), default="validated")
    column_mapping: Mapped[dict] = mapped_column(JSON, default=dict)
    total_rows: Mapped[int] = mapped_column(Integer, default=0)
    valid_rows: Mapped[int] = mapped_column(Integer, default=0)
    error_rows: Mapped[int] = mapped_column(Integer, default=0)
    duplicate_rows: Mapped[int] = mapped_column(Integer, default=0)
    to_create: Mapped[int] = mapped_column(Integer, default=0)
    to_update: Mapped[int] = mapped_column(Integer, default=0)
    parsed_rows: Mapped[list] = mapped_column(JSON, default=list)
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    applied_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))


class StockImportError(Base):
    __tablename__ = "stock_import_errors"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uid)
    import_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stock_imports.id", ondelete="CASCADE"), index=True)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    row_number: Mapped[int] = mapped_column(Integer)
    field: Mapped[str | None] = mapped_column(String(60))
    message: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(String(10), default="error")  # error | warning


# --------------------------------------------------------------------------- published inventory
class StockPublication(Base):
    """Immutable. A Postgres trigger (see migration) rejects UPDATE/DELETE."""

    __tablename__ = "stock_publications"
    __table_args__ = (
        UniqueConstraint("tenant_id", "version"),
        UniqueConstraint("tenant_id", "idempotency_key"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    idempotency_key: Mapped[str] = mapped_column(String(80))
    content_hash: Mapped[str] = mapped_column(String(64))
    item_count: Mapped[int] = mapped_column(Integer)
    available_count: Mapped[int] = mapped_column(Integer)
    published_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    published_by_name: Mapped[str | None] = mapped_column(String(160))
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    owner_confirmation: Mapped[str] = mapped_column(Text)  # exact statement the owner confirmed
    regulatory_config_version: Mapped[int] = mapped_column(Integer)
    client_platform: Mapped[str | None] = mapped_column(String(20))


class PublishedInventory(Base):
    """Immutable copy of the public fields at publication time."""

    __tablename__ = "published_inventory"
    __table_args__ = (Index("ix_pubinv_pub_name", "publication_id", "name"),)
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uid)
    publication_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stock_publications.id", ondelete="RESTRICT"), index=True)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"), index=True)
    medicine_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("medicines.id", ondelete="SET NULL"))
    name: Mapped[str] = mapped_column(String(200))
    brand_name: Mapped[str | None] = mapped_column(String(200))
    generic_name: Mapped[str | None] = mapped_column(String(200))
    composition: Mapped[str | None] = mapped_column(Text)
    strength: Mapped[str | None] = mapped_column(String(80))
    dosage_form: Mapped[str | None] = mapped_column(String(60))
    pack_size: Mapped[str | None] = mapped_column(String(60))
    manufacturer: Mapped[str | None] = mapped_column(String(200))
    availability: Mapped[str] = mapped_column(String(20))
    mrp: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    selling_price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    ptr: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))


class PublicationAuditLog(Base):
    __tablename__ = "publication_audit_logs"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    publication_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("stock_publications.id"))
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(40))  # preview | publish | publish_replayed | blocked
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    ip_address: Mapped[str | None] = mapped_column(String(45))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# --------------------------------------------------------------------------- documents, notifications, billing
class DocumentStorage(Base, TimestampMixin):
    __tablename__ = "document_storage"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uid)
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(40))  # logo | pharmacist_photo | licence | identity | other
    storage_key: Mapped[str] = mapped_column(String(400), unique=True)
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    is_public: Mapped[bool] = mapped_column(Boolean, default=False)  # only logo / pharmacist photo
    scan_status: Mapped[str] = mapped_column(String(20), default="not_scanned")  # clean | infected | not_scanned
    verification_status: Mapped[str] = mapped_column(String(20), default="pending")
    expires_on: Mapped[date | None] = mapped_column(Date)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (UniqueConstraint("tenant_id", "dedupe_key"),)
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(40))  # stock_due | stock_overdue | import_failed | verification | doc_expiry
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    dedupe_key: Mapped[str] = mapped_column(String(120))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    push_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class NotificationPreference(Base):
    __tablename__ = "notification_preferences"
    __table_args__ = (UniqueConstraint("user_id", "tenant_id"),)
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uid)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"))
    prefs: Mapped[dict] = mapped_column(JSON, default=dict)  # {"stock_due": true, ...}


class Subscription(Base, TimestampMixin):
    """Billing is deliberately independent of regulatory verification."""

    __tablename__ = "subscriptions"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), unique=True)
    plan: Mapped[str] = mapped_column(String(20), default="trial")  # trial | base | premium (see services/plans.py)
    status: Mapped[str] = mapped_column(String(20), default="trialing")  # trialing | active | past_due | cancelled
    current_period_end: Mapped[date | None] = mapped_column(Date)
    payment_status: Mapped[str] = mapped_column(String(20), default="none")
    feature_limits: Mapped[dict] = mapped_column(JSON, default=dict)  # {"max_medicines": 2000}


class Payment(Base, TimestampMixin):
    """One attempt to buy or renew a plan. Provider-agnostic (see services/payments.py).

    created -> pending (owner says they paid / gateway checkout started) -> paid | failed | cancelled
    """

    __tablename__ = "payments"
    __table_args__ = (UniqueConstraint("provider", "provider_order_id"),)
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uid)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    plan: Mapped[str] = mapped_column(String(20))
    amount_paise: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    status: Mapped[str] = mapped_column(String(20), default="created", index=True)
    provider: Mapped[str] = mapped_column(String(30), default="manual")
    provider_order_id: Mapped[str | None] = mapped_column(String(120))
    provider_payment_id: Mapped[str | None] = mapped_column(String(120))  # gateway id, or UTR for manual
    payer_note: Mapped[str | None] = mapped_column(Text)
    admin_note: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    period_start: Mapped[date | None] = mapped_column(Date)
    period_end: Mapped[date | None] = mapped_column(Date)
    raw: Mapped[dict] = mapped_column(JSON, default=dict)  # provider payloads, for support


class PlatformSetting(Base):
    """Platform-wide switches an admin can flip without a deploy (see services/platform_settings.py)."""

    __tablename__ = "platform_settings"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class PlatformAuditLog(Base):
    __tablename__ = "platform_audit_logs"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uid)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("tenants.id", ondelete="SET NULL"), index=True)
    action: Mapped[str] = mapped_column(String(60), index=True)
    entity: Mapped[str | None] = mapped_column(String(60))
    entity_id: Mapped[str | None] = mapped_column(String(60))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    ip_address: Mapped[str | None] = mapped_column(String(45))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class RegulatoryConfig(Base):
    """Versioned, append-only regulatory configuration (see regulatory.py)."""

    __tablename__ = "regulatory_configs"
    __table_args__ = (UniqueConstraint("region", "version"),)
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uid)
    region: Mapped[str] = mapped_column(String(10), default="UP")
    version: Mapped[int] = mapped_column(Integer)
    config: Mapped[dict] = mapped_column(JSON)
    change_note: Mapped[str] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
