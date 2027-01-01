"""Overlapping runs, as in a browser: a click stops the current script run and starts the
next one at once, in another thread, even if the old run is still blocked in a slow call.

``AppTest`` waits for each run to end, so it cannot show what happens in between.
"""

import threading
from unittest.mock import MagicMock

from streamlit.proto.WidgetStates_pb2 import WidgetStates
from streamlit.runtime import Runtime
from streamlit.runtime.caching.storage.dummy_cache_storage import MemoryCacheStorageManager
from streamlit.runtime.media_file_manager import MediaFileManager
from streamlit.runtime.memory_media_file_storage import MemoryMediaFileStorage
from streamlit.runtime.pages_manager import PagesManager
from streamlit.runtime.scriptrunner.script_cache import ScriptCache
from streamlit.runtime.scriptrunner_utils.script_requests import RerunData
from streamlit.testing.v1.element_tree import parse_tree_from_messages
from streamlit.testing.v1.local_script_runner import LocalScriptRunner

from rental_search_agent.models import RentalSearchResponse
from tests.fixtures.app_harness import FakeBackend

TIMEOUT = 20


class SlowBackend(FakeBackend):
    """Ids name the city. While ``gate`` is clear, a fetch blocks; ``entered`` says it began."""

    def __init__(self, listings):
        super().__init__(listings)
        self.gate, self.entered = threading.Event(), threading.Event()
        self.gate.set()

    def search(self, filters):
        self.calls.append(filters)
        self.entered.set()
        assert self.gate.wait(TIMEOUT)
        if self.error:
            raise self.error
        homes = [x.model_copy(update={"id": f"{filters.location}-{x.id}"}) for x in self.listings]
        return RentalSearchResponse(listings=homes, total_count=len(homes))


class Browser:
    """Clicks buttons of an ``AppTest`` app without waiting for the run before."""

    def __init__(self, app):
        self.app, self.runs = app, []
        self.widgets = app._tree.get_widget_states()
        self.runtime = MagicMock(spec=Runtime)
        self.runtime.media_file_mgr = MediaFileManager(MemoryMediaFileStorage("/mock/media"))
        self.runtime.dataframe_source_mgr = MagicMock()
        self.runtime.cache_storage_manager = MemoryCacheStorageManager()
        self.runtime.bidi_component_registry = app._bidi_component_manager

    def _message_box(self):
        return next(t for t in self.app.text_input if t.label == "Message").id

    @staticmethod
    def _entry(states, widget_id):
        for widget in states.widgets:
            if widget.id == widget_id:
                return widget
        widget = states.widgets.add()
        widget.id = widget_id
        return widget

    def click(self, label, message=None, **boxes):
        """Press the button with this label or key, with these texts in the named boxes."""
        states = WidgetStates()
        for key, text in boxes.items():
            self._entry(self.widgets, self.app.text_input(key=key).id).string_value = text
        states.CopyFrom(self.widgets)
        if message is not None:
            self._entry(states, self._message_box()).string_value = message
        button = next(b for b in self.app.button if label in (b.label, b.key))
        self._entry(states, button.id).trigger_value = True
        Runtime._instance = self.runtime
        if self.runs:
            self.runs[-1].request_stop()
        PagesManager.uses_pages_directory = None
        pages = PagesManager(self.app._script_path, ScriptCache(), setup_watcher=False)
        run = LocalScriptRunner(self.app._script_path, self.app.session_state, pages)
        run.request_rerun(RerunData(widget_states=states, page_script_hash=self.app._page_hash))
        run.start()
        self.runs.append(run)
        return run

    def finished(self, run, timeout):
        run._script_thread.join(timeout)
        return not run._script_thread.is_alive()

    def settle(self):
        """Wait for every run to end, then let ``app`` show what the last one drew."""
        assert all(self.finished(run, TIMEOUT) for run in self.runs), "a run never ended"
        self.app._tree = parse_tree_from_messages(self.runs[-1].forward_msgs())
        self.app._tree._runner = self.app


def unanswered(messages):
    """Tool calls not answered directly after the message that made them. Providers reject those."""
    bad, waiting = [], []
    for message in messages:
        if message["role"] == "tool":
            (waiting.remove if message["tool_call_id"] in waiting else bad.append)(message["tool_call_id"])
        else:
            bad += waiting
            waiting = [call["id"] for call in message.get("tool_calls") or []]
    return bad + waiting
