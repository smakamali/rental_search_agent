"""Executes one run, from start to finish, on the calling thread."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session, sessionmaker

from rental_search_agent.api.schemas import Criteria
from rental_search_agent.api.views import criteria_to_prefs
from rental_search_agent.auth_principal import Principal
from rental_search_agent.backends import get_search_backend
from rental_search_agent.capability_policy import CapabilityPolicy
from rental_search_agent.db.limits import is_paused
from rental_search_agent.db.models import Run, Search
from rental_search_agent.db.runs import add_event, finish, held_run
from rental_search_agent.db.searches import NotFound, lock_search, save_state
from rental_search_agent.db.state_codec import state_from_json
from rental_search_agent.logging_config import clear_run_id, describe_error, set_run_id
from rental_search_agent.search_progress import (
    PHASE_START,
    STAGE_APPLY_PROX,
    STAGE_CALC_PROX,
    STAGE_PREPARE,
    STAGE_SCORE,
    STAGE_SEARCH,
)
from rental_search_agent.service_settings import ServiceSettings
from rental_search_agent.session_runtime import clear_runtime, set_runtime
from rental_search_agent.worker.messages import UNRANKED, missed_cities, people_warnings, step_failed
from rental_search_agent.workflows.preference_search import run_preference_search
from rental_search_agent.workflows.state import SearchState

logger = logging.getLogger(__name__)

STAGES = {
    STAGE_PREPARE: "prepare",
    STAGE_SEARCH: "search",
    STAGE_CALC_PROX: "commute",
    STAGE_APPLY_PROX: "limits",
    STAGE_SCORE: "rank",
}


class _Stop(Exception):
    """End the run early. ``code`` is None when the run is no longer ours to end."""

    def __init__(self, code: str | None) -> None:
        super().__init__(code)
        self.code = code


def execute(run_id: UUID, *, worker: str, sessions: sessionmaker[Session], settings: ServiceSettings) -> None:
    """Run what ``claim`` gave this worker, and record how it ended."""
    set_run_id(str(run_id))
    try:
        _Execution(run_id, worker, sessions).run()
    except _Stop as stop:
        if stop.code:
            _end(sessions, run_id, worker, stop.code)
        else:
            logger.warning("Run is no longer ours run_id=%s", run_id)
    except Exception as error:
        logger.error("Run failed run_id=%s: %s", run_id, describe_error(error))
        _end(sessions, run_id, worker, "internal")
    finally:
        clear_runtime()
        clear_run_id()


def _end(sessions: sessionmaker[Session], run_id: UUID, worker: str, code: str) -> None:
    with sessions.begin() as db:
        finish(db, run_id, worker, "cancelled" if code == "cancelled" else "failed", code, _now())


def _now() -> datetime:
    return datetime.now(timezone.utc)


class _Execution:
    def __init__(self, run_id: UUID, worker: str, sessions: sessionmaker[Session]) -> None:
        self.run_id, self.worker, self.sessions = run_id, worker, sessions

    def run(self) -> None:
        with self._ours() as (db, run):
            self._may_go_on(db, run)
            self.user_id, self.search_id, self.kind, self.criteria = run.user_id, run.search_id, run.kind, run.criteria
            self.before = state_from_json(db.get_one(Search, run.search_id).state)
        principal = Principal(kind="authenticated", user_id=str(self.user_id))
        set_runtime(principal, prefs_holder={})  # never anyone's saved preferences
        outcome = run_preference_search(
            self.before,
            criteria_to_prefs(Criteria.model_validate(self.criteria)),
            None,
            policy=CapabilityPolicy(principal=principal),
            progress=self._progress,
            checkpoint=self._checkpoint,
            fetching=self._fetching,
        )
        if outcome.status == "failed":
            raise _Stop("source_unavailable")
        if outcome.status == "rejected":  # start_run checked these criteria, so this is our mistake
            raise RuntimeError("a planned run was rejected")
        warnings = people_warnings(outcome.state, self.criteria.get("qualitative_preferences") or "")
        needs = "ranking" if step_failed(warnings) and outcome.state.search_master else None
        with self.sessions.begin() as db:
            search = self._search(db)
            if not finish(db, self.run_id, self.worker, "succeeded", None, _now()):
                raise _Stop(None)
            self._save(search, outcome.state, needs=needs, warnings=warnings, content_days=None)

    @contextmanager
    def _ours(self) -> Iterator[tuple[Session, Run]]:
        """A short transaction with the run held, unless it was given up or deleted meanwhile."""
        with self.sessions.begin() as db:
            run = held_run(db, self.run_id, self.worker)
            if run is None:
                raise _Stop(None)
            yield db, run

    @staticmethod
    def _may_go_on(db: Session, run: Run) -> None:
        if run.cancel_requested:
            raise _Stop("cancelled")
        if is_paused(db):
            raise _Stop("paused")

    def _search(self, db: Session) -> Search:
        """Held before the run, as everywhere, so that two transactions cannot wait for each other."""
        try:
            return lock_search(db, self.user_id, self.search_id)
        except NotFound:
            raise _Stop(None) from None

    def _save(self, search: Search, state: SearchState, **how) -> None:
        save_state(search, state, criteria=self.criteria, now=_now(), **how)

    def _progress(self, name: str, phase: str, _ok: bool = True, _count: int | None = None) -> None:
        if phase == PHASE_START and name in STAGES:
            with self._ours() as (db, _run):
                add_event(db, self.run_id, "stage", {"stage": STAGES[name]})

    @contextmanager
    def _fetching(self) -> Iterator[None]:
        """The last look before money is spent."""
        if self.kind != "search":
            raise RuntimeError("a ranking update tried to fetch")
        with self._ours() as (db, run):
            self._may_go_on(db, run)
            run.fetch_started_at = _now()
        yield

    def _checkpoint(self, state: SearchState) -> None:
        """Keep homes as soon as they are paid for."""
        if state.search_master is self.before.search_master:
            return
        found = bool(state.search_master)
        with self.sessions.begin() as db:
            search = self._search(db)
            run = held_run(db, self.run_id, self.worker)
            if run is None:
                raise _Stop(None)
            self._save(
                search,
                state,
                needs="ranking" if found else None,
                warnings=[*missed_cities(state), *([UNRANKED] if found else [])],
                content_days=get_search_backend().permissions.max_content_age_days,
            )
            cancelled = run.cancel_requested
        if cancelled:
            raise _Stop("cancelled")
