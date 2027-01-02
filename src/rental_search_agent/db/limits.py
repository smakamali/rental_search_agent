"""What people may use in a day, and the switch that pauses paid work."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from rental_search_agent.db.models import AppSetting, UsageEvent
from rental_search_agent.service_settings import ServiceSettings

# The last midnight anyone using the app has, so "tomorrow" is true for all of them.
DAY_ZONE = ZoneInfo("America/Vancouver")
_LOCK = 5_433_001  # any number nothing else in this database locks


def day_start(now: datetime) -> datetime:
    return now.astimezone(DAY_ZONE).replace(hour=0, minute=0, second=0, microsecond=0)


def is_paused(db: Session) -> bool:
    row = db.get(AppSetting, "paused", populate_existing=True)
    return bool(row and row.value)


def set_paused(db: Session, paused: bool) -> None:
    db.execute(
        insert(AppSetting)
        .values(key="paused", value=paused)
        .on_conflict_do_update(index_elements=["key"], set_={"value": paused})
    )


class LimitReached(Exception):
    """``needed`` units were asked for and only ``left`` remain today, for this person or the whole app."""

    def __init__(self, scope: str, needed: int, left: int) -> None:
        super().__init__(f"{scope} limit reached: {needed} needed, {left} left")
        self.scope, self.needed, self.left = scope, needed, left


def reserve(
    db: Session, *, settings: ServiceSettings, user_id: UUID, kind: str, units: int, run_id: UUID, now: datetime
) -> None:
    """Count what a run will use, or refuse. Lasts only if the caller commits."""
    # One at a time for everyone, because one of the limits is everyone's.
    db.execute(select(func.pg_advisory_xact_lock(_LOCK)))
    used = select(func.coalesce(func.sum(UsageEvent.units), 0)).where(
        UsageEvent.kind == kind, UsageEvent.created_at >= day_start(now)
    )
    limits = {
        "city_search": (settings.city_searches_user, settings.city_searches_app),
        "ranking": (settings.rankings_user, settings.rankings_app),
    }[kind]
    for scope, limit, query in zip(("user", "app"), limits, (used.where(UsageEvent.user_id == user_id), used)):
        left = max(0, limit - db.scalar(query))
        if units > left:
            raise LimitReached(scope, units, left)
    db.add(UsageEvent(user_id=user_id, run_id=run_id, kind=kind, units=units, created_at=now))
    db.flush()


def refund(db: Session, run_id: UUID) -> None:
    """Give back what a run reserved, for one that ended before it cost anything."""
    db.execute(update(UsageEvent).where(UsageEvent.run_id == run_id).values(units=0))
