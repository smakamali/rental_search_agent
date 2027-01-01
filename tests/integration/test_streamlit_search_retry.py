"""Search must fetch until the homes on screen match the form."""

import pytest

from rental_search_agent.adapter import SearchBackendError
from tests.fixtures.app_harness import FakeBackend, press, running_app
from tests.fixtures.sample_data import sample_listings

PREFS = {"location": "Vancouver", "listing_type": "for_rent", "min_bedrooms": "1", "qualitative_preferences": "balcony"}


@pytest.fixture
def backend():
    return FakeBackend(sample_listings(2))


def cities(backend):
    return [f.location for f in backend.calls]


def test_retry_after_a_failed_search_fetches_the_new_city(tmp_path, monkeypatch, backend):
    with running_app(tmp_path, monkeypatch, prefs=PREFS, backend=backend) as (app, _):
        press(app, "Search with preferences")
        app.text_input(key="pref_location").set_value("Burnaby")
        backend.error = SearchBackendError("source down")
        press(app, "Search")
        backend.error = None
        press(app, "Search")
        assert cities(backend) == ["Vancouver, BC", "Burnaby, BC", "Burnaby, BC"]
        assert app.session_state["apply_warnings"] == []
        press(app, "Search")
        assert len(backend.calls) == 3  # now they match, so this only re-ranks


def test_saving_first_and_searching_later_fetches_the_new_city(tmp_path, monkeypatch, backend):
    with running_app(tmp_path, monkeypatch, prefs=PREFS, backend=backend) as (app, _):
        press(app, "Search with preferences")
        app.text_input(key="pref_location").set_value("Burnaby")
        press(app, "Save preferences")
        press(app, "Search")
        assert cities(backend) == ["Vancouver, BC", "Burnaby, BC"]


def test_changing_back_after_a_failure_does_not_pay_again(tmp_path, monkeypatch, backend):
    with running_app(tmp_path, monkeypatch, prefs=PREFS, backend=backend) as (app, _):
        press(app, "Search with preferences")
        backend.error = SearchBackendError("source down")
        app.text_input(key="pref_location").set_value("Burnaby")
        press(app, "Search")
        backend.error = None
        app.text_input(key="pref_location").set_value("Vancouver")
        press(app, "Search")
        assert cities(backend) == ["Vancouver, BC", "Burnaby, BC"]
