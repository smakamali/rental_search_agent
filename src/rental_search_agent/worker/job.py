"""What every kind of run does the same way, whatever it is for."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session, sessionmaker

from rental_search_agent.auth_principal import Principal
from rental_search_agent.db.limits import is_paused
from rental_search_agent.db.models import Run, Search
from rental_search_agent.db.runs import finish, held_run
from rental_search_agent.db.searches import NotFound, lock_search
from rental_search_agent.service_settings import ServiceSettings

logger = logging.getLogger(__name__)


class Stop(Exception):
    """End the run early. ``code`` is None when the run is no longer ours to end."""

    def __init__(self, code: str | None) -> None:
        super().__init__(code)
        self.code = code


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Job:
    """One run. ``load`` reads what it needs while holding it, and ``work`` does it."""

    def __init__(self, run_id: UUID, worker: str, sessions: sessionmaker[Session], settings: ServiceSettings) -> None:
        self.run_id, self.worker, self.sessions, self.settings = run_id, worker, sessions, settings

    def run(self) -> None:
        with self.ours() as (db, run):
            self.may_go_on(db, run)
            self.user_id, self.search_id, self.kind, self.criteria = run.user_id, run.search_id, run.kind, run.criteria
            self.load(run, db.get_one(Search, run.search_id))
        self.principal = Principal(kind="authenticated", user_id=str(self.user_id))
        self.work()

    def load(self, run: Run, search: Search) -> None:
        raise NotImplementedError

    def work(self) -> None:
        raise NotImplementedError

    @contextmanager
    def ours(self) -> Iterator[tuple[Session, Run]]:
        """A short transaction with the run held, unless it was given up or deleted meanwhile."""
        with self.sessions.begin() as db:
            yield db, self.hold(db)

    def hold(self, db: Session) -> Run:
        run = held_run(db, self.run_id, self.worker)
        if run is None:
            raise Stop(None)
        return run

    @contextmanager
    def finishing(self) -> Iterator[tuple[Session, Search]]:
        """The last transaction: what is saved in it is there if and only if the run succeeded."""
        with self.sessions.begin() as db:
            search = self.search(db)
            if not finish(db, self.run_id, self.worker, "succeeded", None, utc_now()):
                raise Stop(None)
            yield db, search

    @staticmethod
    def may_go_on(db: Session, run: Run) -> None:
        if run.cancel_requested:
            raise Stop("cancelled")
        if is_paused(db):
            raise Stop("paused")

    def search(self, db: Session) -> Search:
        """Held before the run, as everywhere, so that two transactions cannot wait for each other."""
        try:
            return lock_search(db, self.user_id, self.search_id)
        except NotFound:
            raise Stop(None) from None
