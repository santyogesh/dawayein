import re
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, field_validator

T = TypeVar("T")
MOBILE_RE = re.compile(r"^[6-9]\d{9}$")
SLUG_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{1,58}[a-z0-9])$")
RESERVED_SLUGS = {"api", "admin", "app", "dashboard", "login", "www", "static", "assets", "help", "about", "dawayein",
                  "docs", "healthz", "favicon-ico", "robots-txt", "pricing", "plans"}


def normalize_mobile(v: str) -> str:
    v = re.sub(r"[\s\-()]", "", v or "")
    if v.startswith("+91"):
        v = v[3:]
    elif v.startswith("91") and len(v) == 12:
        v = v[2:]
    elif v.startswith("0") and len(v) == 11:
        v = v[1:]
    if not MOBILE_RE.match(v):
        raise ValueError("Enter a valid 10-digit Indian mobile number")
    return v


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


# ---------------------------------------------------------------- auth
class OtpRequest(BaseModel):
    mobile: str
    full_name: str | None = Field(default=None, max_length=120)

    @field_validator("mobile")
    @classmethod
    def _m(cls, v):
        return normalize_mobile(v)


class OtpVerify(BaseModel):
    mobile: str
    code: str = Field(min_length=6, max_length=6)
    device_name: str | None = Field(default=None, max_length=120)
    platform: Literal["android", "web"] | None = None

    @field_validator("mobile")
    @classmethod
    def _m(cls, v):
        return normalize_mobile(v)


class PinLogin(BaseModel):
    mobile: str
    pin: str = Field(pattern=r"^\d{4,6}$")
    device_name: str | None = None
    platform: Literal["android", "web"] | None = None

    @field_validator("mobile")
    @classmethod
    def _m(cls, v):
        return normalize_mobile(v)


class PasswordRegister(BaseModel):
    mobile: str
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)
    device_name: str | None = Field(default=None, max_length=120)
    platform: Literal["android", "web"] | None = None

    @field_validator("mobile")
    @classmethod
    def _m(cls, v):
        return normalize_mobile(v)


class PasswordLogin(BaseModel):
    mobile: str
    password: str = Field(min_length=1, max_length=128)
    device_name: str | None = Field(default=None, max_length=120)
    platform: Literal["android", "web"] | None = None

    @field_validator("mobile")
    @classmethod
    def _m(cls, v):
        return normalize_mobile(v)


class PasswordChange(BaseModel):
    current_password: str | None = None
    new_password: str = Field(min_length=8, max_length=128)


class SetPin(BaseModel):
    pin: str = Field(pattern=r"^\d{4,6}$")


class RefreshIn(BaseModel):
    refresh_token: str


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: "UserOut"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    mobile: str
    full_name: str | None
    is_super_admin: bool


class SessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    device_name: str | None
    platform: str | None
    created_at: datetime
    last_used_at: datetime
    current: bool = False


class PushTokenIn(BaseModel):
    push_token: str = Field(max_length=255)


# ---------------------------------------------------------------- pharmacy
class PharmacyCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    slug: str | None = None
    licence_number: str = Field(min_length=3, max_length=80)
    licence_holder_name: str = Field(min_length=2, max_length=160)
    licence_holder_address: str | None = None
    address_line: str = Field(min_length=5)
    locality: str | None = None
    district: str
    pincode: str | None = Field(default=None, pattern=r"^\d{6}$")
    phone: str
    category: Literal["retail", "hospital"] = "retail"

    @field_validator("slug")
    @classmethod
    def _slug(cls, v):
        if v is None:
            return v
        v = v.lower().strip()
        if not SLUG_RE.match(v) or v in RESERVED_SLUGS:
            raise ValueError("Use 3-60 lowercase letters, numbers or hyphens")
        return v

    @field_validator("phone")
    @classmethod
    def _p(cls, v):
        return normalize_mobile(v)


class PharmacyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    licence_holder_name: str | None = None
    licence_holder_address: str | None = None
    address_line: str | None = None
    locality: str | None = None
    district: str | None = None
    pincode: str | None = Field(default=None, pattern=r"^\d{6}$")
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    phone: str | None = None
    whatsapp: str | None = None
    email: str | None = None
    business_hours: dict[str, str] | None = None
    gstin: str | None = Field(default=None, max_length=15)

    @field_validator("phone", "whatsapp")
    @classmethod
    def _p(cls, v):
        return normalize_mobile(v) if v else v


SENSITIVE_PROFILE_FIELDS = {"name", "licence_holder_name", "licence_holder_address", "address_line", "district", "pincode"}


class LicenceIn(BaseModel):
    licence_number: str = Field(min_length=3, max_length=80)
    licence_form: str | None = None
    issuing_authority: str | None = None
    valid_from: date | None = None
    valid_until: date | None = None


class LicenceOut(LicenceIn):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    verification_status: str


class PharmacistIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    registration_number: str = Field(min_length=2, max_length=60)
    pharmacy_council: str = "Uttar Pradesh State Pharmacy Council"
    qualification: str | None = None
    registration_valid_until: date | None = None
    is_primary: bool = True


class PharmacistOut(PharmacistIn):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    verification_status: str
    photo_document_id: uuid.UUID | None


# ---------------------------------------------------------------- inventory
class MedicineIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    brand_name: str | None = None
    generic_name: str | None = None
    composition: str | None = None
    strength: str | None = None
    dosage_form: str | None = None
    pack_size: str | None = None
    manufacturer: str | None = None
    barcode: str | None = None
    schedule: str | None = None
    mrp: Decimal | None = Field(default=None, ge=0)
    selling_price: Decimal | None = Field(default=None, ge=0)
    ptr: Decimal | None = Field(default=None, ge=0)
    quantity: int = Field(default=0, ge=0)
    low_stock_threshold: int = Field(default=5, ge=0)
    status_override: Literal["available", "low_stock", "out_of_stock"] | None = None


class MedicinePatch(BaseModel):
    name: str | None = None
    brand_name: str | None = None
    generic_name: str | None = None
    composition: str | None = None
    strength: str | None = None
    dosage_form: str | None = None
    pack_size: str | None = None
    manufacturer: str | None = None
    barcode: str | None = None
    schedule: str | None = None
    mrp: Decimal | None = Field(default=None, ge=0)
    selling_price: Decimal | None = Field(default=None, ge=0)
    ptr: Decimal | None = Field(default=None, ge=0)
    quantity: int | None = Field(default=None, ge=0)
    low_stock_threshold: int | None = Field(default=None, ge=0)
    status_override: Literal["available", "low_stock", "out_of_stock"] | None = None
    clear_status_override: bool = False
    expected_version: int | None = None  # optimistic concurrency


class BatchIn(BaseModel):
    batch_number: str = Field(min_length=1, max_length=60)
    expiry_date: date | None = None
    quantity: int = Field(ge=0)
    purchase_price: Decimal | None = Field(default=None, ge=0)
    supplier_name: str | None = None
    purchase_invoice_ref: str | None = None


class BatchOut(BatchIn):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID


class InventoryItemOut(BaseModel):
    id: uuid.UUID  # medicine id
    name: str
    brand_name: str | None
    generic_name: str | None
    composition: str | None
    strength: str | None
    dosage_form: str | None
    pack_size: str | None
    manufacturer: str | None
    barcode: str | None
    schedule: str | None
    mrp: Decimal | None
    selling_price: Decimal | None
    ptr: Decimal | None
    quantity: int
    low_stock_threshold: int
    status: str
    status_override: str | None
    version: int
    last_modified_at: datetime
    nearest_expiry: date | None = None


# ---------------------------------------------------------------- publishing
class PublishIn(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=80)
    confirm: Literal[True]
    confirmation_text: str = Field(min_length=10, max_length=500)
    expected_content_hash: str | None = None  # hash shown in preview; rejects if inventory changed since
    client_platform: Literal["android", "web"] | None = None


class PublicationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    version: int
    content_hash: str
    item_count: int
    available_count: int
    published_by_name: str | None
    published_at: datetime
    client_platform: str | None


class TenantStatusIn(BaseModel):
    status: Literal["active", "rejected", "suspended", "pending_verification"]
    reason: str | None = None


class VerifyIn(BaseModel):
    status: Literal["verified", "rejected", "pending"]
    note: str | None = None


class AdminUserPatch(BaseModel):
    is_active: bool | None = None
    is_super_admin: bool | None = None
    full_name: str | None = Field(default=None, max_length=120)


class AnnouncementIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    body: str = Field(min_length=3, max_length=2000)
    tenant_ids: list[uuid.UUID] | None = None
    status: Literal["active", "rejected", "suspended", "pending_verification"] | None = None
    district: str | None = None
    only_overdue: bool = False


class TeamMemberIn(BaseModel):
    mobile: str
    full_name: str = Field(min_length=2, max_length=120)
    password: str | None = Field(default=None, min_length=8, max_length=128)
    role: Literal["owner", "staff"] = "staff"

    @field_validator("mobile")
    @classmethod
    def _m(cls, v):
        return normalize_mobile(v)


class RegulatoryConfigIn(BaseModel):
    config: dict
    change_note: str = Field(min_length=5)


TokenOut.model_rebuild()
