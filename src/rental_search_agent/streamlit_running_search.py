"""Keeps a search's results safe when a click stops the Streamlit script running it.

Streamlit stops a script at its next Streamlit call, session state included, and starts the
next run straight away, even while the old one is still waiting for listings. So results are
saved in this plain object, which the old script can always write to, and the next run takes
them over. It waits first only if homes are being fetched, because those are paid for.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator, Sequence
from contextlib import contextmanager

from rental_search_agent.workflows.state import SearchState


class RunningSearch:
    def __init__(self, warnings: Sequence[str] = ()) -> None:
        self.state: SearchState | None = None  # the latest state worth keeping
        self.complete = False
        self.warnings = tuple(warnings)  # those on screen when it started
        self._fetching = False
        self._taken_over = False
        self._changed = threading.Condition()

    def begin_fetch(self) -> bool:
        """Claim the time to fetch homes. False if a newer run has taken over: do not fetch."""
        with self._changed:
            self._fetching = not self._taken_over
            return self._fetching

    def end_fetch(self) -> None:
        with self._changed:
            self._fetching = False
            self._changed.notify_all()

    def save(self, state: SearchState) -> None:
        with self._changed:
            if not self._taken_over:
                self.state = state

    def finish(self, state: SearchState) -> None:
        with self._changed:
            if not self._taken_over:
                self.state, self.complete = state, True

    def take_over(self) -> bool:
        """Claim the results for a newer run. False while homes are still being fetched."""
        with self._changed:
            self._taken_over = self._taken_over or not self._fetching
            return self._taken_over

    def wait_for_fetch(self, timeout: float) -> bool:
        with self._changed:
            return self._changed.wait_for(lambda: not self._fetching, timeout)


@contextmanager
def ends_fetch(running: RunningSearch) -> Iterator[RunningSearch]:
    """However this block ends, a newer run must not be left waiting."""
    try:
        yield running
    finally:
        running.end_fetch()
