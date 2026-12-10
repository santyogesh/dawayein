from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import Principal, get_principal
from ..models import AuthSession, OtpCode, User
from ..schemas import (OtpRequest, OtpVerify, PinLogin, PushTokenIn, RefreshIn, SessionOut, SetPin, TokenOut,
                       UserOut)
from ..security import (create_access_token, generate_otp, hash_secret, new_refresh_token, rate_limit, sha256,
                        verify_secret)
from ..services.common import audit, send_sms

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def _issue(db: Session, user: User, device_name: str | None, platform: str | None) -> TokenOut:
    s = get_settings()
    refresh = new_refresh_token()
    sess = AuthSession(user_id=user.id, refresh_hash=sha256(refresh), device_name=device_name, platform=platform,
                       expires_at=datetime.now(timezone.utc) + timedelta(days=s.refresh_token_days))
    db.add(sess)
    db.commit()
    return TokenOut(access_token=create_access_token(user.id, sess.id, user.is_super_admin), refresh_token=refresh,
                    expires_in=s.access_token_minutes * 60, user=UserOut.model_validate(user))


def _send_otp(db: Session, mobile: str, purpose: str) -> dict:
    s = get_settings()
    code = generate_otp()
    db.add(OtpCode(mobile=mobile, code_hash=hash_secret(code), purpose=purpose,
                   expires_at=datetime.now(timezone.utc) + timedelta(seconds=s.otp_ttl_seconds)))
    db.commit()
    send_sms(mobile, f"{code} is your Dawayein verification code. Valid for 5 minutes. Do not share it.")
    out = {"sent": True, "expires_in": s.otp_ttl_seconds}
    if s.dev_echo_otp and not s.is_production:
        out["dev_otp"] = code
    return out


@router.post("/register")
def register(body: OtpRequest, request: Request, db: Session = Depends(get_db)):
    """Start registration: creates the user if new and sends an OTP. Response is identical for existing users."""
    rate_limit(request, "otp", get_settings().rate_limit_auth_per_minute)
    user = db.scalars(select(User).where(User.mobile == body.mobile)).first()
    if user is None:
        db.add(User(mobile=body.mobile, full_name=body.full_name))
        db.commit()
    return _send_otp(db, body.mobile, "register")


@router.post("/login")
def login(body: OtpRequest, request: Request, db: Session = Depends(get_db)):
    """Request a login OTP. Same response whether or not the number is registered (no enumeration)."""
    rate_limit(request, "otp", get_settings().rate_limit_auth_per_minute)
    user = db.scalars(select(User).where(User.mobile == body.mobile)).first()
    if user is None or not user.is_active:
        return {"sent": True, "expires_in": get_settings().otp_ttl_seconds}
    return _send_otp(db, body.mobile, "login")


@router.post("/verify-otp", response_model=TokenOut)
def verify_otp(body: OtpVerify, request: Request, db: Session = Depends(get_db)):
    rate_limit(request, "verify", get_settings().rate_limit_auth_per_minute)
    now = datetime.now(timezone.utc)
    otp = db.scalars(select(OtpCode).where(OtpCode.mobile == body.mobile, OtpCode.consumed_at.is_(None),
                                           OtpCode.expires_at > now).order_by(OtpCode.created_at.desc())).first()
    bad = HTTPException(400, detail={"code": "invalid_otp", "message": "Wrong or expired code"})
    if otp is None or otp.attempts >= get_settings().otp_max_attempts:
        raise bad
    otp.attempts += 1
    if not verify_secret(body.code, otp.code_hash):
        db.commit()
        raise bad
    otp.consumed_at = now
    user = db.scalars(select(User).where(User.mobile == body.mobile)).first()
    if user is None or not user.is_active:
        db.commit()
        raise bad
    user.mobile_verified_at = user.mobile_verified_at or now
    audit(db, "auth.login_otp", actor=user, request=request)
    return _issue(db, user, body.device_name, body.platform)


@router.post("/login-pin", response_model=TokenOut)
def login_pin(body: PinLogin, request: Request, db: Session = Depends(get_db)):
    rate_limit(request, "pin", 5)
    user = db.scalars(select(User).where(User.mobile == body.mobile)).first()
    if user is None or not user.pin_hash or not user.is_active or not verify_secret(body.pin, user.pin_hash):
        raise HTTPException(400, detail={"code": "invalid_pin", "message": "Wrong mobile number or PIN"})
    audit(db, "auth.login_pin", actor=user, request=request)
    return _issue(db, user, body.device_name, body.platform)


@router.post("/pin")
def set_pin(body: SetPin, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    p.user.pin_hash = hash_secret(body.pin)
    audit(db, "auth.pin_set", actor=p.user)
    db.commit()
    return {"ok": True}


@router.post("/refresh", response_model=TokenOut)
def refresh(body: RefreshIn, db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    sess = db.scalars(select(AuthSession).where(AuthSession.refresh_hash == sha256(body.refresh_token))).first()
    if sess is None or sess.revoked_at or sess.expires_at < now:
        raise HTTPException(401, detail={"code": "session_revoked", "message": "Please log in again."})
    user = db.get(User, sess.user_id)
    # rotate refresh token
    new = new_refresh_token()
    sess.refresh_hash = sha256(new)
    sess.last_used_at = now
    db.commit()
    s = get_settings()
    return TokenOut(access_token=create_access_token(user.id, sess.id, user.is_super_admin), refresh_token=new,
                    expires_in=s.access_token_minutes * 60, user=UserOut.model_validate(user))


@router.post("/logout")
def logout(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    db.execute(update(AuthSession).where(AuthSession.id == p.session_id).values(revoked_at=datetime.now(timezone.utc)))
    db.commit()
    return {"ok": True}


@router.post("/logout-all")
def logout_all(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    db.execute(update(AuthSession).where(AuthSession.user_id == p.user.id, AuthSession.revoked_at.is_(None))
               .values(revoked_at=datetime.now(timezone.utc)))
    audit(db, "auth.logout_all", actor=p.user)
    db.commit()
    return {"ok": True}


@router.get("/me", response_model=UserOut)
def me(p: Principal = Depends(get_principal)):
    return p.user


@router.get("/sessions", response_model=list[SessionOut])
def sessions(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    rows = db.scalars(select(AuthSession).where(AuthSession.user_id == p.user.id, AuthSession.revoked_at.is_(None))
                      .order_by(AuthSession.last_used_at.desc())).all()
    return [SessionOut.model_validate(r).model_copy(update={"current": r.id == p.session_id}) for r in rows]


@router.delete("/sessions/{session_id}")
def revoke_session(session_id: str, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    db.execute(update(AuthSession).where(AuthSession.id == session_id, AuthSession.user_id == p.user.id)
               .values(revoked_at=datetime.now(timezone.utc)))
    db.commit()
    return {"ok": True}


@router.post("/push-token")
def push_token(body: PushTokenIn, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    sess = db.get(AuthSession, p.session_id)
    sess.push_token = body.push_token
    db.commit()
    return {"ok": True}
