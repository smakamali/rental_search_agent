"""A click during a run stops Streamlit's script. Homes already paid for must survive it."""

import threading
from unittest.mock import patch

from streamlit.runtime.scriptrunner import get_script_run_ctx

from rental_search_agent.adapter import SearchBackendError
from rental_search_agent.models import RentalSearchResponse
from rental_search_agent.streamlit_running_search import RunningSearch
from rental_search_agent.workflows.state import SearchState
from tests.fixtures.app_harness import FakeBackend, fake_scores, press, running_app
from tests.fixtures.sample_data import sample_listings

PREFS = {"location": "Vancouver", "listing_type": "for_rent", "min_bedrooms": "1", "qualitative_preferences": "balcony"}


def click():
    """What a click does to a running script: it is told to stop at its next Streamlit call."""
    get_script_run_ctx().script_requests.request_stop()


class CityBackend(FakeBackend):
    """Homes whose ids name the city they were fetched for."""

    click_during_fetch = False

    def search(self, filters):
        self.calls.append(filters)
        if self.click_during_fetch:
            self.click_during_fetch = False
            click()
        if self.error:
            raise self.error
        homes = [x.model_copy(update={"id": f"{filters.location}-{x.id}"}) for x in self.listings]
        return RentalSearchResponse(listings=homes, total_count=len(homes))


def click_while_scoring(listings, **_kwargs):
    click()
    return fake_scores(listings)


INTERRUPTED = (
    "That search was interrupted, so these homes may not be ranked yet. "
    "Press Search to rank them."
)


def shown(app):
    return [x["id"] for x in app.session_state["display_list"]]


def test_click_while_fetching_keeps_the_homes(tmp_path, monkeypatch):
    backend = CityBackend(sample_listings(2))
    with running_app(tmp_path, monkeypatch, prefs=PREFS, backend=backend) as (app, _):
        backend.click_during_fetch = True
        press(app, "Search with preferences")
        app.run()
        assert shown(app) == ["Vancouver, BC-mls-001", "Vancouver, BC-mls-002"]
        assert app.session_state["apply_warnings"] == [INTERRUPTED]
        press(app, "Search")
        assert not app.exception
        assert len(backend.calls) == 1
        assert app.session_state["last_sort_by"] == "match_score"
        assert app.session_state["apply_warnings"] == []


def test_click_while_fetching_a_second_city_keeps_the_new_homes(tmp_path, monkeypatch):
    backend = CityBackend(sample_listings(1))
    with running_app(tmp_path, monkeypatch, prefs=PREFS, backend=backend) as (app, _):
        press(app, "Search with preferences")
        app.text_input(key="pref_location").set_value("Burnaby")
        backend.click_during_fetch = True
        press(app, "Search")
        press(app, "Search")  # this press is itself the click that interrupted the search
        assert shown(app) == ["Burnaby, BC-mls-001"]
        assert len(backend.calls) == 2


def test_click_while_a_search_is_failing_still_reports_and_charges(tmp_path, monkeypatch):
    backend = CityBackend([])
    backend.error = SearchBackendError("source down")
    with running_app(tmp_path, monkeypatch, prefs=PREFS, backend=backend, guest=True) as (app, _):
        backend.click_during_fetch = True
        press(app, "Search with preferences")
        app.run()
        assert app.session_state["anon_searches_used"] == 1
        assert app.session_state["apply_warnings"] == ["source down"]


def test_next_run_waits_for_a_fetch_that_is_still_going(tmp_path, monkeypatch):
    """Streamlit starts the next run at once, while the old one is still fetching."""
    backend = CityBackend([])
    with running_app(tmp_path, monkeypatch, prefs=PREFS, backend=backend) as (app, _):
        running = RunningSearch()
        app.session_state["_running_search"] = running
        home = sample_listings(1)[0].model_dump()
        found = SearchState(messages=app.session_state["messages"], display_list=[home],
                            search_master=[home], display_source="search")

        def finish_later():
            running.save(found)
            running.done.set()

        timer = threading.Timer(0.6, finish_later)
        timer.start()
        app.run()
        timer.join()
        assert shown(app) == ["mls-001"]
        assert app.session_state["_running_search"] is None


def test_click_while_ranking_a_second_search_keeps_the_new_homes(tmp_path, monkeypatch):
    backend = CityBackend(sample_listings(2))
    with running_app(tmp_path, monkeypatch, prefs=PREFS, backend=backend) as (app, _):
        press(app, "Search with preferences")
        app.text_input(key="pref_location").set_value("Burnaby")
        with patch(
            "rental_search_agent.preference_apply.score_listings_by_preferences",
            side_effect=click_while_scoring,
        ):
            press(app, "Search")
        app.run()
        press(app, "Search")
        assert not app.exception
        assert len(backend.calls) == 2  # Vancouver, then Burnaby once
        assert [x["id"] for x in app.session_state["display_list"]] == [
            "Burnaby, BC-mls-001",
            "Burnaby, BC-mls-002",
        ]
