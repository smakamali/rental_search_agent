"""What people may use in a day, and the switch that pauses paid work."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from rental_search_agent.db.models import AppSetting

# The last midnight anyone using the app has, so "tomorrow" is true for all of them.
DAY_ZONE = ZoneInfo("America/Vancouver")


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
