"""Searching from the form after a chat search: the right cities, paid for once."""

import pytest

from rental_search_agent.adapter import SearchBackendError
from rental_search_agent.models import RentalSearchResponse
from tests.fixtures.app_harness import FakeBackend, press, running_app, say, tool_call
from tests.fixtures.sample_data import sample_listings

PREFS = {"location": "Vancouver", "listing_type": "for_rent", "min_bedrooms": "1", "qualitative_preferences": "balcony"}


class CityBackend(FakeBackend):
    """Homes whose ids name the city they were fetched for."""

    def search(self, filters):
        self.calls.append(filters)
        if self.error:
            raise self.error
        homes = [x.model_copy(update={"id": f"{filters.location}-{x.id}"}) for x in self.listings]
        return RentalSearchResponse(listings=homes, total_count=len(homes))


@pytest.fixture
def backend():
    return CityBackend(sample_listings(1))


def chat_search(*cities, **extra):
    """One assistant message that searches each city, then a reply."""
    calls = [
        tool_call("rental_search", {"filters": {"location": c, "min_bedrooms": 1, **extra}}, f"search-{c}")
        for c in cities
    ]
    return [("", calls), ("Done.", [])]


def fetched(backend):
    return [f.location for f in backend.calls]


def shown(app):
    return sorted(x["id"] for x in app.session_state["display_list"])


def test_chat_search_that_finds_the_same_homes_is_not_paid_for_again(tmp_path, monkeypatch, backend):
    turns = chat_search("Vancouver", price_max=9000)
    with running_app(tmp_path, monkeypatch, prefs=PREFS, backend=backend, turns=turns) as (app, _):
        press(app, "Search with preferences")
        say(app, "under 9000")
        assert app.session_state["user_preferences"]["budget_max"] == "9000"
        assert len(backend.calls) == 2
        press(app, "Search")
        assert len(backend.calls) == 2


def test_form_ignores_the_city_of_a_chat_search_that_failed(tmp_path, monkeypatch, backend):
    with running_app(tmp_path, monkeypatch, prefs=PREFS, backend=backend, turns=chat_search("Burnaby")) as (app, _):
        press(app, "Search with preferences")
        backend.error = SearchBackendError("source down")
        say(app, "try burnaby")
        backend.error = None
        app.text_input(key="pref_budget_max").set_value("2500")
        press(app, "Search")
        assert fetched(backend) == ["Vancouver, BC", "Burnaby, BC", "Vancouver, BC"]
        assert backend.calls[-1].price_max == 2500


def test_both_cities_of_a_chat_search_outlast_the_next_message(tmp_path, monkeypatch, backend):
    turns = [*chat_search("Burnaby", "Surrey"), ("You're welcome.", [])]
    with running_app(tmp_path, monkeypatch, prefs=PREFS, backend=backend, turns=turns) as (app, _):
        say(app, "Burnaby and Surrey")
        both = shown(app)
        assert len(both) == 2
        say(app, "thanks")
        press(app, "Search")
        assert len(backend.calls) == 2
        assert shown(app) == both


def test_changing_the_budget_searches_both_cities_of_a_chat_search_again(tmp_path, monkeypatch, backend):
    turns = chat_search("Burnaby", "Surrey")
    with running_app(tmp_path, monkeypatch, prefs=PREFS, backend=backend, turns=turns) as (app, _):
        say(app, "Burnaby and Surrey")
        backend.calls.clear()
        app.text_input(key="pref_budget_max").set_value("2500")
        press(app, "Search")
        assert sorted(fetched(backend)) == ["Burnaby, BC", "Surrey, BC"]
