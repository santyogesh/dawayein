"""Authentication and tenant-authorization dependencies.

Tenant isolation is enforced HERE, on the server, for every authenticated request:
  * the caller must hold a user_tenant_roles row for the tenant, and
  * every repository query filters on ctx.tenant_id.
The tenant is never taken from the request body.
"""
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db
from .models import AuthSession, Tenant, User, UserTenantRole
from .security import decode_access_token


def _err(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status, detail={"code": code, "message": message})


@dataclass
class Principal:
    user: User
    session_id: uuid.UUID


@dataclass
class TenantContext:
    user: User
    tenant: Tenant
    role: str
    session_id: uuid.UUID

    @property
    def tenant_id(self) -> uuid.UUID:
        return self.tenant.id


def get_principal(
    request: Request,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> Principal:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise _err(401, "not_authenticated", "Please log in.")
    data = decode_access_token(authorization.split(" ", 1)[1])
    sess = db.get(AuthSession, uuid.UUID(data["sid"]))
    if sess is None or sess.revoked_at is not None or sess.expires_at < datetime.now(timezone.utc):
        raise _err(401, "session_revoked", "This device was logged out. Please log in again.")
    user = db.get(User, uuid.UUID(data["sub"]))
    if user is None or not user.is_active:
        raise _err(401, "user_inactive", "Account disabled.")
    request.state.user_id = user.id
    return Principal(user=user, session_id=sess.id)


def get_tenant_context(
    principal: Principal = Depends(get_principal),
    x_tenant_id: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> TenantContext:
    q = select(UserTenantRole).where(UserTenantRole.user_id == principal.user.id)
    if x_tenant_id:
        try:
            q = q.where(UserTenantRole.tenant_id == uuid.UUID(x_tenant_id))
        except ValueError:
            raise _err(400, "bad_tenant", "Invalid X-Tenant-ID header")
    roles = db.scalars(q).all()
    if not roles:
        # Do not reveal whether the tenant exists.
        raise _err(403, "no_tenant_access", "You do not have access to this pharmacy.")
    if len(roles) > 1 and not x_tenant_id:
        raise _err(400, "tenant_required", "Select a pharmacy (X-Tenant-ID header).")
    role = roles[0]
    tenant = db.get(Tenant, role.tenant_id)
    if tenant is None or tenant.deleted_at is not None:
        raise _err(403, "no_tenant_access", "You do not have access to this pharmacy.")
    if tenant.status == "suspended":
        raise _err(403, "tenant_suspended", "This pharmacy account is suspended. Contact support.")
    return TenantContext(user=principal.user, tenant=tenant, role=role.role, session_id=principal.session_id)


def require_owner(ctx: TenantContext = Depends(get_tenant_context)) -> TenantContext:
    if ctx.role != "owner":
        raise _err(403, "owner_required", "Only the pharmacy owner can do this.")
    return ctx


def require_super_admin(principal: Principal = Depends(get_principal)) -> Principal:
    if not principal.user.is_super_admin:
        raise _err(403, "admin_required", "Platform administrator access required.")
    return principal
