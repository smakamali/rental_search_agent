"""Runs: the queue between the web app and the worker."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from rental_search_agent.api.views import criteria_to_prefs
from rental_search_agent.db.limits import is_paused, reserve
from rental_search_agent.db.models import Run, Search
from rental_search_agent.db.searches import active_run, open_search
from rental_search_agent.db.state_codec import state_from_json
from rental_search_agent.models import RentalSearchFilters
from rental_search_agent.search_regions import canonicalize_search_locations
from rental_search_agent.service_settings import ServiceSettings
from rental_search_agent.workflows.preference_search import plan_preference_search

if TYPE_CHECKING:
    from rental_search_agent.api.schemas import Criteria


class Paused(Exception):
    """Paid work is switched off for now."""


class Busy(Exception):
    """Another run is changing this search."""

    def __init__(self, run_id: UUID) -> None:
        super().__init__("another run is active")
        self.run_id = run_id


class Stale(Exception):
    """The browser acted on something that has changed since. It must reload."""


class NotReady(Exception):
    """These criteria cannot be searched."""


def start_run(
    db: Session,
    *,
    settings: ServiceSettings,
    user_id: UUID,
    search_id: UUID,
    key: str,
    action: str,
    criteria: Criteria,
    base_version: int,
    now: datetime,
) -> Run:
    """Queue a run and count what it will use, or change nothing. The caller commits."""
    search = open_search(db, user_id, search_id, now)  # held, so clicks are handled one by one
    repeated = db.scalar(select(Run).where(Run.user_id == user_id, Run.idempotency_key == key))
    if repeated:
        if repeated.search_id != search_id:
            raise Stale
        return repeated
    if is_paused(db):
        raise Paused
    if active := active_run(db, search_id):
        raise Busy(active.id)
    if base_version != search.version:
        raise Stale
    planned, units = _plan(search, criteria)
    if planned != action:
        raise Stale
    run = Run(
        search_id=search_id, user_id=user_id, kind=action, idempotency_key=key, criteria=criteria.model_dump(), created_at=now
    )
    db.add(run)
    db.flush()
    kind = "city_search" if action == "search" else "ranking"
    reserve(db, settings=settings, user_id=user_id, kind=kind, units=units, run_id=run.id, now=now)
    return run


def _plan(search: Search, criteria: Criteria) -> tuple[str, int]:
    """What these criteria need, worked out the way the worker will, and how many units that is."""
    request = plan_preference_search(state_from_json(search.state), criteria_to_prefs(criteria), None)
    if request.kind == "rerank":
        return "rerank", 1
    if request.kind == "error":
        raise NotReady
    try:
        filters = RentalSearchFilters.model_validate(request.filters)
    except ValidationError:
        raise NotReady from None
    return "search", len(canonicalize_search_locations(filters.location_list()))
