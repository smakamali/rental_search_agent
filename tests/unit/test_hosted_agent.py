"""The agent loop as the web service runs it: for someone else, on our bill."""

import json
import logging
from unittest.mock import patch

import pytest

from rental_search_agent import session_runtime
from rental_search_agent.auth_principal import Principal
from rental_search_agent.backends.errors import SearchBackendError
from rental_search_agent.chat_summary import summarize_conversation_for_preferences
from rental_search_agent.client import run_agent_step_events
from rental_search_agent.listing_analysis import analyze_listing_against_preferences
from rental_search_agent.logging_config import clear_run_id, get_run_id, set_run_id
from rental_search_agent.models import RentalSearchResponse
from rental_search_agent.session_runtime import Hosted, SearchRefused, clear_runtime, set_runtime
from tests.fixtures.sample_data import sample_listing
from tests.fixtures.scripted_model import ScriptedModel, call

SECRET = "1234 Secret Street"
ASKED = [{"role": "system", "content": "s"}, {"role": "user", "content": f"2 bed near {SECRET}"}]
SEARCH = call("rental_search", filters={"min_bedrooms": 2, "location": ["Vancouver, BC", "Burnaby, BC"]})


@pytest.fixture
def hosted():
    """Runs a turn as the service does. ``searched`` holds what was asked for before each fetch."""
    searched, prefs = [], {"qualitative_preferences": ""}

    def turn(*rounds, before_search=searched.append, source=None, stubborn=False, **how):
        set_runtime(
            Principal(kind="authenticated", user_id="u1"), prefs_holder=prefs, hosted=Hosted(before_search=before_search)
        )
        model = ScriptedModel(*rounds, stubborn=stubborn)
        found = RentalSearchResponse(listings=[sample_listing()], total_count=1)
        with patch("rental_search_agent.client.search", side_effect=source or (lambda _f: found)) as search:
            events = list(run_agent_step_events(model, "m", ASKED, **how))
        return events[-1]["messages"], model, search

    turn.searched, turn.prefs = searched, prefs
    yield turn
    clear_runtime()


def _tool_answers(messages):
    return [json.loads(m["content"]) for m in messages if m["role"] == "tool"]


def test_searches_are_counted_before_they_are_paid_for(hosted):
    order = []

    def source(_filters):
        order.append("search")
        return RentalSearchResponse(listings=[], total_count=0)

    hosted([SEARCH], "Nothing.", before_search=lambda cities: order.append(cities), source=source)
    assert order == [2, "search"]


def test_a_refused_search_is_not_made_and_the_model_hears_why(hosted):
    def refuse(_cities):
        raise SearchRefused("Used up for today.")

    messages, _, search = hosted([SEARCH], "Sorry, that is all for today.", before_search=refuse)
    assert not search.called
    assert _tool_answers(messages)[0]["error"] == "Used up for today."
    assert messages[-1]["content"] == "Sorry, that is all for today."


def test_anything_else_ends_the_turn(hosted):
    class Stopped(Exception):
        pass

    def stop(_cities):
        raise Stopped

    with pytest.raises(Stopped):
        hosted([SEARCH], "never said", before_search=stop)


def test_preferences_stay_in_the_run(hosted):
    with patch.object(session_runtime, "get_preference_store_for") as store:
        hosted([SEARCH], "Done.")
    assert hosted.prefs["min_bedrooms"] == "2"
    assert not store.called


def test_the_model_is_not_told_what_the_source_said(hosted):
    def fail(_filters):
        raise SearchBackendError(f"actor 99 failed for {SECRET}")

    messages, *_ = hosted([SEARCH], "Sorry.", source=fail)
    assert "99" not in json.dumps(messages[2:])
    assert "could not be reached" in _tool_answers(messages)[0]["error"]


def test_a_model_that_never_answers_is_made_to(hosted):
    look = [call("summarize_listings")]
    messages, model, _ = hosted(look, look, look, look, max_rounds=3)
    assert [c["tool_choice"] for c in model.calls] == ["auto", "auto", "none"]
    assert messages[-1] == {"role": "assistant", "content": "That is as far as I got."}


def test_a_model_that_ignores_that_is_answered_for(hosted):
    messages, *_ = hosted([call("summarize_listings")], max_rounds=1, stubborn=True)
    assert messages[-1]["role"] == "assistant" and messages[-1]["content"]
    assert not _tool_answers(messages)


def test_the_run_keeps_its_own_name_in_the_log(hosted):
    set_run_id("the-run")
    try:
        hosted("Hello.")
        assert get_run_id() == "the-run"
    finally:
        clear_run_id()


def test_nothing_anyone_typed_reaches_the_log(hosted, caplog):
    caplog.set_level(logging.DEBUG, logger="rental_search_agent")

    def fail(_filters):
        raise SearchBackendError(f"no homes near {SECRET}")

    hosted(
        [call("rental_search", filters={"min_bedrooms": SECRET, "location": "Vancouver, BC"})],
        [SEARCH],
        [call("geocode_location", location=SECRET)],
        [call("filter_listings", sort_by=SECRET)],
        RuntimeError(f"bad request: {SECRET}"),  # the stream; then it is asked again without one
        "Done.",
        source=fail,
    )
    broken = ScriptedModel(answer=lambda _sent: RuntimeError(f"bad request: {SECRET}"))
    with (
        patch("rental_search_agent.chat_summary.get_llm_client_and_model", return_value=(broken, "m")),
        patch("rental_search_agent.listing_analysis.get_llm_client_and_model", return_value=(broken, "m")),
        patch("rental_search_agent.match_scoring.embed_texts", side_effect=RuntimeError(SECRET)),
    ):
        summarize_conversation_for_preferences(ASKED)
        analyze_listing_against_preferences(
            sample_listing(), f"balcony\n\nProximity: {SECRET}", stored_prefs={"budget_max": "3000"}
        )
    assert caplog.records
    for record in caplog.records:
        text = logging.Formatter().format(record)  # with its traceback
        assert SECRET not in text, text
