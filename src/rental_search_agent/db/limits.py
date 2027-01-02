"""What people may use in a day, and the switch that pauses paid work."""

from __future__ import annotations

from dataclasses import dataclass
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
# What is counted, and the settings that limit it: ``<name>_user`` and ``<name>_app``.
LIMITS = {
    "city_search": "city_searches",
    "ranking": "rankings",
    "chat_message": "chat_messages",
    "summary": "summaries",
    "route": "routes",
}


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
    db: Session, *, settings: ServiceSettings, user_id: UUID, kind: str, units: int, run_id: UUID | None, now: datetime
) -> UsageEvent:
    """Count what will be used, or refuse. Lasts only if the caller commits."""
    # One at a time for everyone, because one of the limits is everyone's.
    db.execute(select(func.pg_advisory_xact_lock(_LOCK)))
    so_far = select(func.coalesce(func.sum(UsageEvent.units), 0)).where(
        UsageEvent.kind == kind, UsageEvent.created_at >= day_start(now)
    )
    for scope, query in (("user", so_far.where(UsageEvent.user_id == user_id)), ("app", so_far)):
        left = max(0, getattr(settings, f"{LIMITS[kind]}_{scope}") - db.scalar(query))
        if units > left:
            raise LimitReached(scope, units, left)
    used = UsageEvent(user_id=user_id, run_id=run_id, kind=kind, units=units, created_at=now)
    db.add(used)
    db.flush()
    return used


def refund(db: Session, run_id: UUID) -> None:
    """Give back what a run reserved, for one that ended before it cost anything."""
    db.execute(update(UsageEvent).where(UsageEvent.run_id == run_id).values(units=0))


@dataclass(frozen=True)
class Use:
    kind: str
    used: int
    limit: int


def usage_today(db: Session, settings: ServiceSettings, user_id: UUID, now: datetime) -> list[Use]:
    """What one person has used since midnight, of everything that is counted."""
    rows = db.execute(
        select(UsageEvent.kind, func.sum(UsageEvent.units))
        .where(UsageEvent.user_id == user_id, UsageEvent.created_at >= day_start(now))
        .group_by(UsageEvent.kind)
    )
    used = {kind: int(units) for kind, units in rows}
    return [Use(kind, used.get(kind, 0), getattr(settings, f"{name}_user")) for kind, name in LIMITS.items()]
