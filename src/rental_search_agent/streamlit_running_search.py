"""Keeps a search's results safe when a click stops the Streamlit script running it.

Streamlit stops a script at its next Streamlit call, session state included, and starts the
next run straight away, even while the old one is still waiting for listings. So results are
saved in this plain object, which the old script can always write to. The next run waits for
it and then stores what it holds.
"""

from __future__ import annotations

import threading

from rental_search_agent.workflows.state import SearchState


class RunningSearch:
    def __init__(self) -> None:
        self.state: SearchState | None = None  # the latest state worth keeping
        self.complete = False
        self.done = threading.Event()  # the script running it has stopped, for any reason

    def save(self, state: SearchState) -> None:
        self.state = state

    def finish(self, state: SearchState) -> None:
        self.state = state
        self.complete = True
