from datetime import datetime, timedelta, timezone


def freshness(last_published_at: datetime | None, cfg: dict, now: datetime | None = None) -> dict:
    """Configurable freshness policy: never | current | due | overdue.

    A reminder or a reminder acknowledgement NEVER counts. Only a confirmed publication does.
    """
    now = now or datetime.now(timezone.utc)
    interval = timedelta(days=cfg.get("stock_update_interval_days", 7))
    warn = timedelta(days=cfg.get("due_warning_days", 2))
    if last_published_at is None:
        return {"status": "never", "next_due_at": None, "overdue_by_days": None, "interval_days": interval.days}
    if last_published_at.tzinfo is None:
        last_published_at = last_published_at.replace(tzinfo=timezone.utc)
    due_at = last_published_at + interval
    if now > due_at:
        status = "overdue"
    elif now >= due_at - warn:
        status = "due"
    else:
        status = "current"
    return {
        "status": status,
        "next_due_at": due_at.isoformat(),
        "overdue_by_days": max(0, (now - due_at).days) if status == "overdue" else 0,
        "interval_days": interval.days,
    }
