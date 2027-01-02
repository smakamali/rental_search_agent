"""The form shows the saved preferences, including ones the assistant filled in."""

import json

import pytest

from tests.fixtures.app_harness import FakeBackend, press, running_app, say, tool_call
from tests.fixtures.sample_data import sample_listings

EMPTY = {"qualitative_preferences": "balcony"}
FILTERS = {"location": "Burnaby", "min_bedrooms": 1, "max_bedrooms": 3, "min_bathrooms": 1, "min_sqft": 500,
           "price_max": 3000, "listing_type": "for_sale"}
TURNS = [("", [tool_call("rental_search", {"filters": FILTERS})]), ("Found some.", [])]


def box(app, name):
    return app.text_input(key=f"pref_{name}").value


def hint(app, name):
    return app.text_input(key=f"pref_{name}").placeholder


@pytest.mark.parametrize("guest", [False, True])
def test_preferences_filled_by_chat_show_and_survive_the_next_search(tmp_path, monkeypatch, guest):
    backend = FakeBackend(sample_listings(2))
    with running_app(tmp_path, monkeypatch, prefs=EMPTY, backend=backend, guest=guest, turns=TURNS) as (app, _):
        say(app, "1 bed in Burnaby under 3000 to buy")
        names = ("location", "min_bedrooms", "max_bedrooms", "min_bathrooms", "min_sqft")
        assert [hint(app, n) for n in names] == [f"{v} (from chat)" for v in ("Burnaby", "1", "3", "1", "500")]
        assert "3,000" in hint(app, "budget_max")
        press(app, "Search")
        assert not app.exception
        assert [box(app, n) for n in names] == ["Burnaby", "1", "3", "1", "500"]
        assert "3,000" in box(app, "budget_max")
        assert "Enter a location to search." not in app.session_state["apply_warnings"]
        saved = app.session_state["user_preferences"]
        assert (saved["location"], saved["listing_type"]) == ("Burnaby", "for_sale")
        assert len(backend.calls) == 1  # nothing changed, so nothing is paid for again


def test_several_cities_from_chat_can_be_searched_again_from_the_form(tmp_path, monkeypatch):
    backend = FakeBackend(sample_listings(2))
    filters = {"location": ["Vancouver, BC", "Burnaby, BC"], "min_bedrooms": 1}
    turns = [("", [tool_call("rental_search", {"filters": filters})]), ("Found some.", [])]
    with running_app(tmp_path, monkeypatch, prefs=EMPTY, backend=backend, turns=turns) as (app, _):
        say(app, "Vancouver and Burnaby")
        assert hint(app, "location") == "Burnaby, BC; Vancouver, BC (from chat)"
        backend.calls.clear()
        app.text_input(key="pref_budget_max").set_value("2950")
        press(app, "Search")
        assert sorted(f.location for f in backend.calls) == ["Burnaby, BC", "Vancouver, BC"]


def test_chat_does_not_undo_what_is_typed_in_other_boxes(tmp_path, monkeypatch):
    turns = [("", [tool_call("rental_search", {"filters": {"location": "Burnaby", "min_bedrooms": 1}})]), ("Ok.", [])]
    with running_app(tmp_path, monkeypatch, prefs=EMPTY, backend=FakeBackend([]), turns=turns) as (app, _):
        app.text_input(key="pref_min_sqft").set_value("800")
        say(app, "1 bed in Burnaby")
        assert (hint(app, "location"), box(app, "min_sqft")) == ("Burnaby (from chat)", "800")


def test_chat_never_changes_a_text_box_that_may_hold_unsent_typing(tmp_path, monkeypatch):
    # The browser sends typed text only when the form is submitted. Setting the box before
    # that would replace the text, and nothing here could tell.
    with running_app(tmp_path, monkeypatch, prefs=EMPTY, backend=FakeBackend([]), turns=TURNS) as (app, _):
        say(app, "1 bed in Burnaby under 3000 to buy")
        assert not any(b.proto.set_value for b in (*app.text_input, *app.text_area))
        app.text_input(key="pref_location").set_value("Surrey")  # what was typed, now sent
        press(app, "Save preferences")
        assert app.session_state["user_preferences"]["location"] == "Surrey"
        assert app.session_state["user_preferences"]["min_bedrooms"] == "1"


def test_a_city_typed_with_a_bad_budget_is_kept_when_chat_fills_it(tmp_path, monkeypatch):
    with running_app(tmp_path, monkeypatch, prefs=EMPTY, backend=FakeBackend([]), turns=TURNS) as (app, _):
        app.text_input(key="pref_location").set_value("Surrey")
        app.text_input(key="pref_budget_max").set_value("abc")
        press(app, "Search")
        say(app, "1 bed in Burnaby under 3000 to buy")
        assert box(app, "location") == "Surrey"
        app.text_input(key="pref_budget_max").set_value("2500")
        press(app, "Save preferences")
        saved = app.session_state["user_preferences"]
        assert (saved["location"], saved["budget_max"]) == ("Surrey", "2500")


def test_a_value_from_chat_can_be_cleared_once_it_is_in_the_box(tmp_path, monkeypatch):
    with running_app(tmp_path, monkeypatch, prefs=EMPTY, backend=FakeBackend([]), turns=TURNS) as (app, _):
        say(app, "1 bed in Burnaby under 3000 to buy")
        press(app, "Save preferences")
        assert box(app, "min_sqft") == "500"
        app.text_input(key="pref_min_sqft").set_value("")
        press(app, "Save preferences")
        assert (box(app, "min_sqft"), app.session_state["user_preferences"]["min_sqft"]) == ("", "")
        assert hint(app, "min_sqft") == "e.g. 700"


def test_form_starts_from_saved_preferences_and_can_be_cleared(tmp_path, monkeypatch):
    prefs = {"location": "Vancouver", "listing_type": "for_sale", "budget_max": "900000", "require_den": "true",
             "proximity_preferences": "10 min to work", "preferred_directions": "west",
             "qualitative_preferences": "balcony"}
    with running_app(tmp_path, monkeypatch, prefs=prefs, backend=FakeBackend([])) as (app, _):
        assert not app.exception and not app.warning
        assert box(app, "location") == "Vancouver"
        assert app.checkbox(key="pref_require_den").value is True
        assert app.multiselect(key="pref_preferred_directions").value == app.session_state["pref_preferred_directions"] != []
        assert app.text_area(key="pref_qualitative").value == "balcony"
        press(app, "Save preferences")
        kept = json.loads((tmp_path / "preferences.json").read_text(encoding="utf-8"))
        assert {k: kept[k] for k in prefs} == prefs
        app.text_input(key="pref_location").set_value("")
        press(app, "Save preferences")
        app.run()
        assert box(app, "location") == ""
        assert app.session_state["user_preferences"]["location"] == ""


def test_a_city_typed_while_chat_fills_the_same_box_wins(tmp_path, monkeypatch):
    backend = FakeBackend(sample_listings(1))
    with running_app(tmp_path, monkeypatch, prefs=EMPTY, backend=backend) as (app, _):
        # Chat saved Burnaby during the run that this press of Search interrupted.
        app.session_state["user_preferences"] = {**app.session_state["user_preferences"], "location": "Burnaby"}
        app.text_input(key="pref_location").set_value("Surrey")
        app.text_input(key="pref_min_bedrooms").set_value("1")
        press(app, "Search")
        assert [f.location for f in backend.calls] == ["Surrey, BC"]
        assert box(app, "location") == "Surrey"
