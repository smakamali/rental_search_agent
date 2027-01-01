"""End-to-end behaviour of the Streamlit app. Must pass unchanged through the whole milestone."""

import json
from unittest.mock import patch

import pytest

from rental_search_agent.adapter import SearchBackendError
from tests.fixtures.app_harness import FakeBackend, press, running_app, say, tool_call
from tests.fixtures.sample_data import sample_listings

PREFS = {"location": "Vancouver", "listing_type": "for_rent", "min_bedrooms": "1", "qualitative_preferences": "balcony"}
LANDING_SEARCH = "Search with preferences"


@pytest.fixture
def backend():
    return FakeBackend(sample_listings(3))  # mls-001 $2,700, mls-002 $2,900, mls-003 $3,100


@pytest.fixture
def start(tmp_path, monkeypatch, backend):
    def _start(prefs=PREFS, **kwargs):
        return running_app(tmp_path, monkeypatch, prefs=prefs, backend=backend, **kwargs)
    return _start


def ids(app, key="display_list"):
    return [x["id"] for x in app.session_state[key]]


def roles(app):
    return [m["role"] for m in app.session_state["messages"]]


def open_analysis(app, listing):
    app.session_state["analyze_listing_id"] = listing["id"]
    app.session_state["analyze_listing"] = listing
    return app.run()


@pytest.mark.parametrize("listing_type", ["for_rent", "for_sale"])
def test_first_search_fetches_and_ranks(start, backend, listing_type):
    with start({**PREFS, "listing_type": listing_type}) as (app, _):
        press(app, LANDING_SEARCH)
        assert not app.exception
        assert [(f.location, f.listing_type) for f in backend.calls] == [("Vancouver, BC", listing_type)]
        assert ids(app) == ids(app, "master_list") == ids(app, "search_master") == ["mls-001", "mls-002", "mls-003"]
        assert [x["rank"] for x in app.session_state["display_list"]] == [1, 2, 3]
        assert app.session_state["display_source"] == "score"
        assert app.session_state["last_sort_by"] == "match_score"
        assert app.session_state["apply_warnings"] == []
        assert roles(app) == ["system", "assistant", "tool", "assistant", "tool"]


def test_same_criteria_reranks_without_fetching(start, backend):
    with start() as (app, _):
        press(app, LANDING_SEARCH)
        press(app, "Search")
        assert len(backend.calls) == 1
        assert roles(app)[5:] == ["assistant", "tool"]


def test_budget_change_fetches_again_and_keeps_the_raw_results(start, backend):
    with start() as (app, _):
        press(app, LANDING_SEARCH)
        app.text_input(key="pref_budget_max").set_value("2950")
        press(app, "Search")
        assert [f.price_max for f in backend.calls] == [None, 2950]
        assert ids(app) == ["mls-001", "mls-002"]
        assert len(ids(app, "search_master")) == 3


def test_failed_search_keeps_previous_results(start, backend):
    with start() as (app, _):
        press(app, LANDING_SEARCH)
        backend.error = SearchBackendError("source down")
        app.text_input(key="pref_location").set_value("Burnaby")
        press(app, "Search")
        assert app.session_state["apply_warnings"] == ["source down"]
        assert len(ids(app)) == 3
        assert len(roles(app)) == 5


def test_no_matches_is_a_result_not_an_error(start, backend):
    backend.listings = []
    with start() as (app, _):
        press(app, LANDING_SEARCH)
        assert not app.exception
        assert ids(app) == []
        assert app.session_state["apply_warnings"] == []
        assert app.session_state["display_source"] is not None


def test_guest_is_charged_even_when_the_search_fails(start, backend):
    backend.error = SearchBackendError("source down")
    with start(guest=True) as (app, _):
        press(app, LANDING_SEARCH)
        assert app.session_state["anon_searches_used"] == 1


def test_guest_limits_stop_before_fetching(start, backend):
    with start(guest=True) as (app, _):
        app.session_state["anon_searches_used"] = 3
        press(app, LANDING_SEARCH)
        assert app.session_state["apply_warnings"][0].startswith("You've used all 3 free searches")
    with start({**PREFS, "location": "Metro Vancouver"}, guest=True) as (app, _):
        press(app, LANDING_SEARCH)
        assert app.session_state["apply_warnings"] == [
            "Multi-city metro search is available after you sign in with Google."
        ]
        assert app.session_state["anon_searches_used"] == 0
    assert backend.calls == []


def test_chat_search_updates_results_and_fills_empty_preferences(start):
    filters = {"min_bedrooms": 1, "location": "Burnaby", "price_max": 3000}
    turns = [("", [tool_call("rental_search", {"filters": filters})]), ("Found some.", [])]
    with start({**PREFS, "location": ""}, turns=turns) as (app, _):
        say(app, "1 bed in Burnaby under 3000")
        assert not app.exception
        assert ids(app) == ["mls-001", "mls-002"]
        assert len(ids(app, "search_master")) == 3
        assert app.session_state["messages"][-1]["content"] == "Found some."
        assert app.session_state["user_preferences"]["location"] == "Burnaby"
        assert "location = 'Burnaby'" in app.session_state["messages"][0]["content"]


def test_chat_question_waits_for_the_answer(start):
    question = {"prompt": "Which city?", "choices": ["Burnaby", "Surrey"]}
    turns = [("", [tool_call("ask_user", question, "ask-1")]), ("Thanks.", [])]
    with start(turns=turns) as (app, _):
        say(app, "find me a place")
        assert app.session_state["pending_ask"]["prompt"] == "Which city?"
        app.selectbox(key="ask_selectbox_ask-1").set_value("Surrey")
        press(app, "Submit")
        assert app.session_state["pending_ask"] is None
        answers = [m for m in app.session_state["messages"] if m.get("tool_call_id") == "ask-1"]
        assert [json.loads(m["content"]) for m in answers] == [{"answer": "Surrey"}]
        assert app.session_state["messages"][-1]["content"] == "Thanks."


def test_chat_price_sort_is_not_overridden_by_match_score(start):
    args = {"filters": {}, "sort_by": "price", "ascending": False}
    turns = [("", [tool_call("filter_listings", args)]), ("Sorted.", [])]
    with start(turns=turns) as (app, _):
        press(app, LANDING_SEARCH)
        say(app, "most expensive first")
        assert ids(app) == ["mls-003", "mls-002", "mls-001"]
        assert app.session_state["last_sort_by"] == "price"


def test_analysis_runs_once_then_again_after_the_conversation_moves_on(start):
    reply = json.dumps({"key_matches": ["Balcony"], "key_gaps": [], "ai_listing_summary": "A flat."})
    prefs = {**PREFS, "preferred_directions": "west"}
    with start(prefs, turns=[("Noted.", [])], summary="Has a cat.", analysis=reply) as (app, llms):
        press(app, LANDING_SEARCH)
        open_analysis(app, app.session_state["display_list"][0])
        app.run()
        assert app.session_state["analysis_result"]["mls-001"]["key_matches"] == ["Balcony"]
        assert len(llms.analysis.calls) == 1
        prompt = llms.analysis.calls[0]["messages"][1]["content"]
        assert prompt.endswith("User preferences:\nbalcony\n\nFacing: West")
        say(app, "I have a cat")
        assert len(llms.analysis.calls) == 2
        prompt = llms.analysis.calls[1]["messages"][1]["content"]
        assert prompt.endswith("Additional context from conversation:\nHas a cat.")


def test_analysis_without_preferences_asks_for_them(start):
    with start({"location": "Vancouver"}) as (app, llms):
        open_analysis(app, sample_listings(1)[0].model_dump())
        assert [w.value for w in app.warning] == [
            "Set Search Preferences in the sidebar first, then click Analyze again."
        ]
        assert llms.analysis.calls == []


def test_analysis_failure_is_shown(start):
    target = "rental_search_agent.listing_analysis.score_listings_by_preferences"
    with start() as (app, _):
        press(app, LANDING_SEARCH)
        with patch(target, side_effect=ValueError("no score")):
            open_analysis(app, app.session_state["display_list"][0])
        assert [e.value for e in app.error] == ["no score"]
