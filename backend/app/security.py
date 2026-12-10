import hashlib
import hmac
import secrets
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import HTTPException, Request

from .config import get_settings


def hash_secret(value: str) -> str:
    return bcrypt.hashpw(value.encode(), bcrypt.gensalt(rounds=10)).decode()


def verify_secret(value: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(value.encode(), hashed.encode())
    except ValueError:
        return False


def sha256(value: str | bytes) -> str:
    if isinstance(value, str):
        value = value.encode()
    return hashlib.sha256(value).hexdigest()


def generate_otp() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def new_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def create_access_token(user_id: uuid.UUID, session_id: uuid.UUID, is_super_admin: bool) -> str:
    s = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "sid": str(session_id),
        "adm": is_super_admin,
        "iat": now,
        "exp": now + timedelta(minutes=s.access_token_minutes),
        "typ": "access",
    }
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    s = get_settings()
    try:
        data = jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm])
    except jwt.PyJWTError:
        raise HTTPException(401, detail={"code": "invalid_token", "message": "Session expired. Please log in again."})
    if data.get("typ") != "access":
        raise HTTPException(401, detail={"code": "invalid_token", "message": "Invalid token"})
    return data


def sign_storage_key(key: str, expires_at: int) -> str:
    s = get_settings()
    msg = f"{key}:{expires_at}".encode()
    return hmac.new(s.jwt_secret.encode(), msg, hashlib.sha256).hexdigest()


def verify_storage_signature(key: str, expires_at: int, sig: str) -> bool:
    if expires_at < int(time.time()):
        return False
    return hmac.compare_digest(sign_storage_key(key, expires_at), sig)


class RateLimiter:
    """Fixed-window limiter. Uses Redis when available, else in-process memory."""

    def __init__(self):
        self._mem: dict[str, deque] = defaultdict(deque)
        self._redis = None
        try:
            import redis

            r = redis.Redis.from_url(get_settings().redis_url, socket_connect_timeout=0.3)
            r.ping()
            self._redis = r
        except Exception:
            self._redis = None

    def hit(self, key: str, limit: int, window: int = 60) -> None:
        if get_settings().env == "test":
            return
        if self._redis is not None:
            k = f"rl:{key}:{int(time.time() // window)}"
            n = self._redis.incr(k)
            self._redis.expire(k, window)
            if n > limit:
                raise HTTPException(429, detail={"code": "rate_limited", "message": "Too many attempts. Try again in a minute."})
            return
        q = self._mem[key]
        now = time.time()
        while q and q[0] < now - window:
            q.popleft()
        if len(q) >= limit:
            raise HTTPException(429, detail={"code": "rate_limited", "message": "Too many attempts. Try again in a minute."})
        q.append(now)


_limiter: RateLimiter | None = None


def rate_limit(request: Request, bucket: str, limit: int) -> None:
    global _limiter
    if _limiter is None:
        _limiter = RateLimiter()
    ip = request.client.host if request.client else "unknown"
    _limiter.hit(f"{bucket}:{ip}", limit)
