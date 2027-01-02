"""rental-search-worker: takes queued runs from Postgres and does them."""

from __future__ import annotations

import logging
import os
import signal
import socket
import sys
import threading
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy.orm import Session, sessionmaker

from rental_search_agent.db.runs import claim, recover, renew
from rental_search_agent.logging_config import describe_error
from rental_search_agent.proximity import clear_travel_cache
from rental_search_agent.service_settings import ServiceSettings, StartupError, check_startup
from rental_search_agent.worker.cleanup import clean_up
from rental_search_agent.worker.runner import execute

logger = logging.getLogger(__name__)

POLL_SECONDS = 0.5
BEAT_SECONDS = 15
CLEAN_SECONDS = 3600
STOP_SECONDS = 300


class Worker:
    """Several threads that each do one run at a time, and one that says they are alive."""

    def __init__(self, settings: ServiceSettings, sessions: sessionmaker[Session]) -> None:
        self.settings, self.sessions = settings, sessions
        self.name = f"{socket.gethostname()}-{os.getpid()}-{uuid4().hex[:6]}"
        self.retry_after = 2.0
        self._doing: set[UUID] = set()
        self._stopping = threading.Event()
        self._finished = threading.Event()
        self._threads: list[threading.Thread] = []

    def run_one(self) -> bool:
        """Do the oldest queued run. False when there is none."""
        with self.sessions.begin() as db:
            run = claim(db, self.name, datetime.now(timezone.utc))
            run_id = run and run.id
        if run_id is None:
            return False
        self._doing.add(run_id)
        try:
            execute(run_id, worker=self.name, sessions=self.sessions, settings=self.settings)
        finally:
            self._doing.discard(run_id)
        return True

    def start(self) -> None:
        for i in range(self.settings.worker_threads):
            thread = threading.Thread(target=self._work, name=f"run-{i + 1}", daemon=True)
            self._threads.append(thread)
            thread.start()
        for job, every in ((self._beat, BEAT_SECONDS), (self._clean, CLEAN_SECONDS)):
            threading.Thread(target=self._repeat, args=(job, every), name=job.__name__.strip("_"), daemon=True).start()

    def stop(self, timeout: float) -> bool:
        """Take nothing more and wait for what is being done. True when all of it ended."""
        self._stopping.set()
        deadline = time.monotonic() + timeout
        # Short waits, so that a second Ctrl+C is noticed on Windows too.
        while any(t.is_alive() for t in self._threads) and time.monotonic() < deadline:
            time.sleep(0.05)
        self._finished.set()
        return not any(t.is_alive() for t in self._threads)

    def _work(self) -> None:
        while not self._stopping.is_set():
            try:
                wait = 0 if self.run_one() else POLL_SECONDS
            except Exception as error:
                logger.error("Worker thread will try again: %s", describe_error(error))
                wait = self.retry_after
            if wait:
                self._stopping.wait(wait)

    def _repeat(self, job: Callable[[], None], every: float) -> None:
        while not self._finished.is_set():
            try:
                job()
            except Exception as error:
                logger.error("%s will try again: %s", threading.current_thread().name, describe_error(error))
            self._finished.wait(every)

    def _beat(self) -> None:
        """Keep the lease on our runs, and give up on runs whose worker stopped doing so."""
        now = datetime.now(timezone.utc)
        with self.sessions.begin() as db:
            renew(db, self.name, list(self._doing), now)
        with self.sessions.begin() as db:
            recover(db, now)

    def _clean(self) -> None:
        clear_travel_cache()
        done = clean_up(self.sessions, datetime.now(timezone.utc))
        if any(done.values()):
            logger.info("Cleaned up %s", done)


def main() -> int:
    from rental_search_agent.backends import get_search_backend
    from rental_search_agent.client import _load_env_file
    from rental_search_agent.db.engine import make_engine, make_sessions

    _load_env_file(Path.cwd() / ".env")
    try:
        settings = ServiceSettings.from_env(os.environ)
        check_startup(settings, get_search_backend().permissions)
    except StartupError as e:
        print(e, file=sys.stderr)
        return 1
    worker = Worker(settings, make_sessions(make_engine(settings)))
    asked = threading.Event()

    def ask_to_stop(*_args: object) -> None:
        if asked.is_set():
            os._exit(1)
        asked.set()

    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), ask_to_stop)
    worker.start()
    logger.info("Worker %s started with %d thread(s)", worker.name, settings.worker_threads)
    while not asked.is_set():
        time.sleep(0.2)
    logger.info("Worker stopping. Finishing what was started; stop again to quit at once.")
    return 0 if worker.stop(STOP_SECONDS) else 1


if __name__ == "__main__":
    sys.exit(main())
