from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import db_connect_args, get_settings


class Base(DeclarativeBase):
    pass


_engine = None
_SessionLocal = None


def get_engine():
    global _engine, _SessionLocal
    if _engine is None:
        import os
        # Serverless: keep few connections per instance; use the provider's pooled URL.
        kw = {"pool_size": 2, "max_overflow": 3, "pool_recycle": 300} if os.environ.get("VERCEL") else {}
        url = get_settings().database_url
        _engine = create_engine(url, pool_pre_ping=True, future=True, connect_args=db_connect_args(url), **kw)
        _SessionLocal = sessionmaker(bind=_engine, expire_on_commit=False)
    return _engine


def SessionLocal() -> Session:
    get_engine()
    return _SessionLocal()


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
