"""Platform-wide switches stored in the database so an admin can flip them without a deploy."""
from sqlalchemy.orm import Session

from ..models import PlatformSetting

DEFAULTS: dict[str, object] = {
    # Medicine prices (MRP, and PTR for hospital pharmacies) on public pages. Off for now: prices are
    # still saved with each publication, so turning this back on shows them again straight away.
    "public_show_prices": False,
}


def get_all(db: Session) -> dict:
    out = dict(DEFAULTS)
    for row in db.query(PlatformSetting).filter(PlatformSetting.key.in_(list(DEFAULTS))):
        out[row.key] = row.value.get("v")
    return out


def get(db: Session, key: str):
    row = db.get(PlatformSetting, key)
    return row.value.get("v") if row else DEFAULTS[key]


def set_many(db: Session, values: dict, user_id) -> dict:
    for k, v in values.items():
        if k not in DEFAULTS:
            raise KeyError(k)
        if type(v) is not type(DEFAULTS[k]):
            raise TypeError(k)
        row = db.get(PlatformSetting, k)
        if row is None:
            db.add(PlatformSetting(key=k, value={"v": v}, updated_by=user_id))
        else:
            row.value, row.updated_by = {"v": v}, user_id
    db.flush()
    return get_all(db)
