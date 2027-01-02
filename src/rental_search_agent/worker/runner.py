"""Executes one run, from start to finish, on the calling thread."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from rental_search_agent.api.schemas import Criteria
from rental_search_agent.api.views import criteria_to_prefs
from rental_search_agent.backends import get_search_backend
from rental_search_agent.capability_policy import CapabilityPolicy
from rental_search_agent.db.models import Run, Search
from rental_search_agent.db.runs import add_event, finish
from rental_search_agent.db.searches import save_state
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
from rental_search_agent.worker.chat import ChatJob
from rental_search_agent.worker.job import Job, Stop, utc_now
from rental_search_agent.worker.messages import UNRANKED, missed_cities, people_warnings, step_failed
from rental_search_agent.worker.summary import SummaryJob
from rental_search_agent.workflows.chat_criteria import narrowing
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


def execute(run_id: UUID, *, worker: str, sessions: sessionmaker[Session], settings: ServiceSettings) -> None:
    """Run what ``claim`` gave this worker, and record how it ended."""
    set_run_id(str(run_id))
    try:
        _job(run_id, worker, sessions, settings).run()
    except Stop as stop:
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
        finish(db, run_id, worker, "cancelled" if code == "cancelled" else "failed", code, utc_now())


class SearchJob(Job):
    """A search or a new ranking, asked for in the form."""

    def load(self, run: Run, search: Search) -> None:
        self.fresh = bool((run.request or {}).get("fresh"))
        self.before = state_from_json(search.state)

    def work(self) -> None:
        set_runtime(self.principal, prefs_holder={})  # never anyone's saved preferences
        outcome = run_preference_search(
            self.before,
            criteria_to_prefs(Criteria.model_validate(self.criteria)),
            None,
            policy=CapabilityPolicy(principal=self.principal),
            fresh=self.fresh,
            only=narrowing(self.before.messages, self.before.display_list),
            progress=self._progress,
            checkpoint=self._checkpoint,
            fetching=self._fetching,
        )
        if outcome.status == "failed":
            raise Stop("source_unavailable")
        if outcome.status == "rejected":  # start_run checked these criteria, so this is our mistake
            raise RuntimeError("a planned run was rejected")
        warnings = people_warnings(outcome.state, self.criteria.get("qualitative_preferences") or "")
        needs = "ranking" if step_failed(warnings) and outcome.state.search_master else None
        with self.finishing() as (_db, search):
            self._save(search, outcome.state, needs=needs, warnings=warnings, content_days=None)

    def _save(self, search: Search, state: SearchState, **how) -> None:
        save_state(search, state, criteria=self.criteria, now=utc_now(), **how)

    def _progress(self, name: str, phase: str, _ok: bool = True, _count: int | None = None) -> None:
        if phase == PHASE_START and name in STAGES:
            with self.ours() as (db, _run):
                add_event(db, self.run_id, "stage", {"stage": STAGES[name]})

    @contextmanager
    def _fetching(self) -> Iterator[None]:
        """The last look before money is spent."""
        if self.kind != "search":
            raise RuntimeError("a ranking update tried to fetch")
        with self.ours() as (db, run):
            self.may_go_on(db, run)
            run.fetch_started_at = utc_now()
        yield

    def _checkpoint(self, state: SearchState) -> None:
        """Keep homes as soon as they are paid for."""
        if state.search_master is self.before.search_master:
            return
        found = bool(state.search_master)
        with self.sessions.begin() as db:
            search = self.search(db)
            run = self.hold(db)
            self._save(
                search,
                state,
                needs="ranking" if found else None,
                warnings=[*missed_cities(state), *([UNRANKED] if found else [])],
                content_days=get_search_backend().permissions.max_content_age_days,
            )
            cancelled = run.cancel_requested
        if cancelled:
            raise Stop("cancelled")


_JOBS = {"search": SearchJob, "rerank": SearchJob, "chat": ChatJob, "summary": SummaryJob}


def _job(run_id: UUID, worker: str, sessions: sessionmaker[Session], settings: ServiceSettings) -> Job:
    with sessions() as db:
        kind = db.scalar(select(Run.kind).where(Run.id == run_id))
    if kind is None:  # deleted since it was claimed
        raise Stop(None)
    return _JOBS[kind](run_id, worker, sessions, settings)
