"""Runs: the queue between the web app and the worker."""

from __future__ import annotations

from collections.abc import Collection
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from rental_search_agent.api.views import criteria_to_prefs, no_criteria
from rental_search_agent.db.limits import is_paused, refund, reserve
from rental_search_agent.db.models import ACTIVE, Run, RunEvent, Search
from rental_search_agent.db.preferences import defaults_of
from rental_search_agent.db.searches import NotFound, active_run, asked_for, lock_search, open_search
from rental_search_agent.db.state_codec import state_from_json
from rental_search_agent.db.summaries import find_summary, question_about
from rental_search_agent.models import RentalSearchFilters
from rental_search_agent.search_regions import canonicalize_search_locations
from rental_search_agent.service_settings import ServiceSettings
from rental_search_agent.workflows.preference_search import plan_preference_search

if TYPE_CHECKING:
    from rental_search_agent.api.schemas import Criteria

LEASE = timedelta(seconds=60)
START_WITHIN = timedelta(minutes=2)
ENDINGS = ("run_finished", "run_failed")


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
    fresh: bool = False,
    base_version: int,
    now: datetime,
) -> Run:
    """Queue a run and count what it will use, or change nothing. The caller commits."""
    search, repeated = _ready(db, user_id, search_id, key, base_version, now)
    if repeated:
        return repeated
    planned, units = _plan(search, criteria, fresh)
    if planned != action:
        raise Stale
    run = Run(
        search_id=search_id,
        user_id=user_id,
        kind=action,
        idempotency_key=key,
        criteria=criteria.model_dump(),
        request={"fresh": True} if fresh else None,
    )
    return _queue(db, settings, run, "city_search" if action == "search" else "ranking", units, now)


def start_chat(
    db: Session,
    *,
    settings: ServiceSettings,
    user_id: UUID,
    search_id: UUID,
    key: str,
    message: dict[str, Any],
    base_version: int,
    now: datetime,
) -> Run:
    """Queue a message for the assistant. ``message`` has ``text`` or ``selected``, and maybe ``question_id``."""
    search, repeated = _ready(db, user_id, search_id, key, base_version, now)
    if repeated:
        return repeated
    question = state_from_json(search.state).pending_ask or {}
    if message.get("question_id") != question.get("tool_call_id"):
        raise Stale
    chosen = message.get("selected") or []
    if not set(chosen) <= set(question.get("choices") or []) or (len(chosen) > 1 and not question["allow_multiple"]):
        raise NotReady
    # What the form shows: the homes' criteria, or else the ones that found none yet, or the defaults.
    criteria = search.criteria or asked_for(db, search) or (defaults_of(db, user_id)[0] or no_criteria()).model_dump()
    run = Run(
        search_id=search_id, user_id=user_id, kind="chat", idempotency_key=key, criteria=criteria, request=message
    )
    return _queue(db, settings, run, "chat_message", 1, now)


def start_summary(
    db: Session, *, settings: ServiceSettings, user_id: UUID, search_id: UUID, listing_id: str, now: datetime
) -> tuple[dict[str, Any] | None, Run | None]:
    """The summary of a home, or the run that is writing it. Never in the way of a search."""
    search = open_search(db, user_id, search_id, now)
    question = question_about(search, listing_id)
    if question is None:
        raise NotFound
    if found := find_summary(db, search_id, listing_id, question.fingerprint):
        return found, None
    request = {"listing_id": listing_id, "fingerprint": question.fingerprint}
    writing = Run.search_id == search_id, Run.kind == "summary", Run.status.in_(ACTIVE), Run.request == request
    if run := db.scalar(select(Run).where(*writing)):
        return None, run
    if is_paused(db):
        raise Paused
    run = Run(
        search_id=search_id,
        user_id=user_id,
        kind="summary",
        idempotency_key=str(uuid4()),
        criteria=search.criteria or no_criteria().model_dump(),
        request=request,
    )
    return None, _queue(db, settings, run, "summary", 1, now)


def _ready(
    db: Session, user_id: UUID, search_id: UUID, key: str, base_version: int, now: datetime
) -> tuple[Search, Run | None]:
    """The search, held, if a run may start, and the run that was started with this key before."""
    search = open_search(db, user_id, search_id, now)  # held, so clicks are handled one by one
    repeated = db.scalar(select(Run).where(Run.user_id == user_id, Run.idempotency_key == key))
    if repeated:
        if repeated.search_id != search_id:
            raise Stale
        return search, repeated
    if is_paused(db):
        raise Paused
    if active := active_run(db, search_id):
        raise Busy(active.id)
    if base_version != search.version:
        raise Stale
    return search, None


def _queue(db: Session, settings: ServiceSettings, run: Run, kind: str, units: int, now: datetime) -> Run:
    run.created_at = now
    db.add(run)
    db.flush()
    reserve(db, settings=settings, user_id=run.user_id, kind=kind, units=units, run_id=run.id, now=now)
    return run


def _plan(search: Search, criteria: Criteria, fresh: bool) -> tuple[str, int]:
    """What these criteria need, worked out the way the worker will, and how many units that is."""
    request = plan_preference_search(state_from_json(search.state), criteria_to_prefs(criteria), None, fresh=fresh)
    if request.kind == "rerank":
        return "rerank", 1
    if request.kind == "error":
        raise NotReady
    try:
        filters = RentalSearchFilters.model_validate(request.filters)
    except ValidationError:
        raise NotReady from None
    return "search", len(canonicalize_search_locations(filters.location_list()))


# --- The worker's side ----------------------------------------------------


def claim(db: Session, worker: str, now: datetime) -> Run | None:
    """Give the oldest queued run to this worker. Runs another worker is taking are skipped."""
    run = db.scalar(
        select(Run)
        .where(Run.status == "queued")
        .order_by(Run.created_at, Run.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if run:
        run.status, run.worker, run.lease_until = "running", worker, now + LEASE
        add_event(db, run.id, "run_started", {})
    return run


def renew(db: Session, worker: str, run_ids: Collection[UUID], now: datetime) -> None:
    """Keep the runs a worker is doing. One it has dropped must lapse, or its search would stay busy."""
    ours = (Run.status == "running") & (Run.worker == worker) & Run.id.in_(run_ids)
    db.execute(update(Run).where(ours).values(lease_until=now + LEASE))


def recover(db: Session, now: datetime) -> int:
    """Fail runs whose worker is gone, and runs that no worker started. Nothing is done twice."""
    lost = (Run.status == "running") & (Run.lease_until < now)
    never_started = (Run.status == "queued") & (Run.created_at < now - START_WITHIN)
    runs = db.scalars(select(Run).where(lost | never_started).with_for_update(skip_locked=True)).all()
    for run in runs:
        _end(db, run, "failed", "worker_lost" if run.status == "running" else "not_started", now)
    return len(runs)


def held_run(db: Session, run_id: UUID, worker: str) -> Run | None:
    """The run, held, if it is still this worker's to change."""
    return db.scalar(
        select(Run)
        .where(Run.id == run_id, Run.worker == worker, Run.status == "running")
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def finish(db: Session, run_id: UUID, worker: str, status: str, code: str | None, now: datetime) -> bool:
    """End a run. False, and nothing changes, when it is no longer this worker's."""
    run = held_run(db, run_id, worker)
    if run is None:
        return False
    _end(db, run, status, code, now)
    return True


def _end(db: Session, run: Run, status: str, code: str | None, now: datetime) -> None:
    """Every run ends here, once. The caller holds it."""
    unspent = run.kind == "search" and run.fetch_started_at is None
    unwritten = run.kind == "summary" and status != "succeeded"
    if run.worker is None or unspent or unwritten:
        refund(db, run.id)
    run.status, run.error_code, run.finished_at, run.lease_until = status, code, now, None
    add_event(db, run.id, *_ending(code))


def _ending(code: str | None) -> tuple[str, dict[str, str]]:
    return ("run_finished", {}) if code is None else ("run_failed", {"code": code})


def add_event(db: Session, run_id: UUID, type: str, payload: dict[str, Any]) -> None:
    """Add the next event of a run. The caller holds the run, so numbers follow on."""
    last = db.scalar(select(func.max(RunEvent.seq)).where(RunEvent.run_id == run_id)) or 0
    db.add(RunEvent(run_id=run_id, seq=last + 1, type=type, payload=payload))
    db.flush()


# --- Following and cancelling ---------------------------------------------


def run_of(db: Session, user_id: UUID, run_id: UUID, *, hold: bool = False) -> Run:
    query = select(Run).where(Run.id == run_id, Run.user_id == user_id)
    run = db.scalar(query.with_for_update() if hold else query)
    if run is None:
        raise NotFound
    return run


def events_after(db: Session, run_id: UUID, after: int) -> tuple[list[tuple[int | None, str, dict]], bool]:
    """Events newer than ``after`` as (number, type, payload), and whether that is all there will be."""
    # How it stands first: an end recorded between the two reads is then among the events.
    found = db.execute(select(Run.status, Run.error_code).where(Run.id == run_id)).one_or_none()
    rows = db.execute(
        select(RunEvent.seq, RunEvent.type, RunEvent.payload)
        .where(RunEvent.run_id == run_id, RunEvent.seq > after)
        .order_by(RunEvent.seq)
    )
    events = [tuple(row) for row in rows]
    if events and events[-1][1] in ENDINGS:
        return events, True
    if found is None:  # deleted
        return events, True
    if found.status in ACTIVE:
        return events, False
    # Over, but the last event was already sent or has been cleaned up. Say how it ended.
    return [*events, (None, *_ending(found.error_code))], True


def delete_search(db: Session, user_id: UUID, search_id: UUID, now: datetime) -> None:
    """Delete a search and its runs. A worker on one of them finds it gone. What was used still counts."""
    search = lock_search(db, user_id, search_id)
    waiting = select(Run.id).where(Run.search_id == search_id, Run.status == "queued")
    for run_id in db.scalars(waiting).all():
        request_cancel(db, user_id, run_id, now)
    db.delete(search)


def request_cancel(db: Session, user_id: UUID, run_id: UUID, now: datetime) -> None:
    """End a queued run. Ask the worker to stop a running one. Leave a finished one alone."""
    run = run_of(db, user_id, run_id, hold=True)
    if run.status == "queued":
        _end(db, run, "cancelled", "cancelled", now)
    elif run.status == "running":
        run.cancel_requested = True
