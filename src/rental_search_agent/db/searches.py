"""Searches: create, list, open, save, and let go of what may not be kept."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import Row, exists, func, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session

from rental_search_agent.db.models import ACTIVE, Run, Search, User
from rental_search_agent.db.state_codec import clean_json, compact_messages, state_from_json, state_to_json, without_rankings
from rental_search_agent.workflows.state import SearchState

LIST_LIMIT = 50
# Trip times from Google are not ours to keep, so they go once nobody is looking.
TRIPS_KEPT = timedelta(hours=24)


class NotFound(Exception):
    """There is no such search, or it is someone else's. Callers must not tell which."""


def active_run(db: Session, search_id: UUID) -> Run | None:
    """The run that is changing this search. Writing a summary changes nothing."""
    changing = Run.search_id == search_id, Run.status.in_(ACTIVE), Run.kind != "summary"
    return db.scalar(select(Run).where(*changing))


def asked_for(db: Session, search: Search) -> dict | None:
    """What the newest run was asked for, when it did not get as far as saving homes for it."""
    newest = select(Run.status, Run.criteria).where(Run.search_id == search.id).order_by(Run.created_at.desc(), Run.id)
    run = db.execute(newest.limit(1)).one_or_none()
    return run.criteria if run and run.status != "succeeded" and run.criteria != search.criteria else None


def lock_search(db: Session, user_id: UUID, search_id: UUID) -> Search:
    """Someone's own search, held until the transaction ends. Everything that changes one starts here."""
    search = db.scalar(
        select(Search)
        .where(Search.id == search_id, Search.user_id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if search is None:
        raise NotFound
    return search


def open_search(db: Session, user_id: UUID, search_id: UUID, now: datetime) -> Search:
    search = lock_search(db, user_id, search_id)
    if active_run(db, search_id) is None:
        apply_expiry(search, now)
    search.active_at = now
    return search


def new_search(db: Session, user_id: UUID) -> UUID:
    """An empty search: one they never used, or a new one."""
    db.execute(select(User.id).where(User.id == user_id).with_for_update())  # two clicks, one search
    used = exists().where(Run.search_id == Search.id)
    empty = db.scalar(select(Search.id).where(Search.user_id == user_id, Search.criteria.is_(None), ~used).limit(1))
    if empty:
        return empty
    search = Search(user_id=user_id)
    db.add(search)
    db.flush()
    return search.id


def list_searches(db: Session, user_id: UUID) -> Sequence[Row]:
    asked = select(Run.criteria).where(Run.search_id == Search.id).order_by(Run.created_at.desc(), Run.id).limit(1)
    criteria = func.coalesce(Search.criteria, asked.scalar_subquery(), type_=JSONB).label("criteria")
    columns = (Search.id, criteria, Search.home_count, Search.expired, Search.updated_at)
    newest = Search.updated_at.desc(), Search.id
    return db.execute(select(*columns).where(Search.user_id == user_id).order_by(*newest).limit(LIST_LIMIT)).all()


def save_state(
    search: Search,
    state: SearchState,
    *,
    criteria: Mapping[str, Any],
    needs: str | None,
    warnings: Sequence[str],
    now: datetime,
    content_days: int | None,
) -> None:
    """Store a result. ``content_days`` is how long its homes may be kept, or None if they are not new."""
    search.state = state_to_json(replace(state, messages=compact_messages(state.messages)))
    search.criteria = clean_json(dict(criteria))
    search.warnings = clean_json(list(warnings))
    search.home_count = len(state.display_list)
    search.needs = needs
    search.expired = False
    search.updated_at = now
    search.version = (search.version or 0) + 1
    if content_days is not None:
        search.content_expires_at = now + timedelta(days=content_days)


def apply_expiry(search: Search, now: datetime) -> bool:
    """Remove what may no longer be kept. True when something was. Not for a search with an active run."""
    if search.state is None:
        return False
    if search.content_expires_at and search.content_expires_at <= now:
        search.state = search.home_count = search.needs = None
        search.warnings = []
        search.expired = True
        return True
    if now - search.active_at > TRIPS_KEPT:
        return _remove_trips(search)
    return False


def _remove_trips(search: Search) -> bool:
    state = state_from_json(search.state)
    lists = {name: getattr(state, name) for name in ("display_list", "master_list", "search_master")}
    if not any(home.get("proximity") for homes in lists.values() for home in homes):
        return False
    lists = {name: [_without_trips(home) for home in homes] for name, homes in lists.items()}
    search.state = state_to_json(replace(state, messages=without_rankings(state.messages), **lists))
    search.needs = search.needs or "trips"
    return True


def _without_trips(home: dict) -> dict:
    home = {**home, "proximity": None}
    if breakdown := home.get("score_breakdown"):
        home["score_breakdown"] = {
            **breakdown,
            "components": {**(breakdown.get("components") or {}), "proximity": None},
            "checklist": [
                {**item, "observed": None, "status": "unknown", "score": None, "source": None, "detail": "Not available"}
                if item.get("group") == "proximity"
                else item
                for item in breakdown.get("checklist") or []
            ],
        }
    return home
