"""Deletes what may no longer be kept."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, exists, func, or_, select, update
from sqlalchemy.orm import Session, sessionmaker

from rental_search_agent.db.models import ACTIVE, AuthSession, Run, RunEvent, Search
from rental_search_agent.db.searches import TRIPS_KEPT, active_run, apply_expiry
from rental_search_agent.logging_config import describe_error

logger = logging.getLogger(__name__)

EVENTS_KEPT = timedelta(hours=24)
MESSAGES_KEPT = timedelta(days=30)
_LOCK = 5_433_002  # one clean-up at a time
_HAS_TRIPS = Search.state.path_exists("$.*[*].proximity.*")


def clean_up(sessions: sessionmaker[Session], now: datetime) -> dict[str, int]:
    """Delete what has expired and say how much. Does nothing while another clean-up is at it."""
    done = {"searches": 0, "events": 0, "sign_ins": 0}
    with _only_one(sessions) as alone:
        if not alone:
            return done
        for search_id in _expired_searches(sessions, now):
            try:
                with sessions.begin() as db:
                    done["searches"] += _expire(db, search_id, now)
            except Exception as error:
                logger.error("Could not clean up search %s: %s", search_id, describe_error(error))
        with sessions.begin() as db:
            over = select(Run.id).where(Run.finished_at < now - EVENTS_KEPT)
            done["events"] = db.execute(delete(RunEvent).where(RunEvent.run_id.in_(over))).rowcount
            # A message that never got an answer. One that did is part of the conversation.
            old = Run.request.is_not(None) & (Run.finished_at < now - MESSAGES_KEPT)
            db.execute(update(Run).where(old).values(request=None))
            done["sign_ins"] = db.execute(delete(AuthSession).where(AuthSession.expires_at <= now)).rowcount
    return done


@contextmanager
def _only_one(sessions: sessionmaker[Session]) -> Iterator[bool]:
    """True for one caller at a time, across every worker."""
    with sessions.kw["bind"].connect() as c:
        alone = c.scalar(select(func.pg_try_advisory_lock(_LOCK)))
        c.commit()  # the lock belongs to the connection, so nothing stays open
        try:
            yield alone
        finally:
            if alone:
                c.execute(select(func.pg_advisory_unlock(_LOCK)))
                c.commit()


def _expired_searches(sessions: sessionmaker[Session], now: datetime) -> list[UUID]:
    running = exists().where(Run.search_id == Search.id, Run.status.in_(ACTIVE))
    expired = or_(Search.content_expires_at <= now, (Search.active_at < now - TRIPS_KEPT) & _HAS_TRIPS)
    with sessions() as db:
        return list(
            db.scalars(select(Search.id).where(Search.state.is_not(None), expired, ~running).order_by(Search.active_at))
        )


def _expire(db: Session, search_id: UUID, now: datetime) -> bool:
    search = db.scalar(select(Search).where(Search.id == search_id).with_for_update())
    # Someone may have opened it, or started a run, since the list was made.
    return search is not None and active_run(db, search_id) is None and apply_expiry(search, now)
