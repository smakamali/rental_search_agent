"""Searching or re-ranking from saved preferences, without any UI."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from threading import Barrier
from unittest.mock import patch

import pytest

from rental_search_agent.adapter import SearchBackendError
from rental_search_agent.auth_principal import Principal
from rental_search_agent.capability_policy import CapabilityPolicy
from rental_search_agent.logging_config import get_run_id, set_run_id
from rental_search_agent.models import RentalSearchResponse
from rental_search_agent.search_progress import PHASE_END, STAGE_PREPARE
from rental_search_agent.search_regions import format_search_locations
from rental_search_agent.session_runtime import (
    clear_runtime,
    get_runtime_principal,
    get_searches_used,
    set_runtime,
)
from rental_search_agent.workflows.agent_results import answer_question
from rental_search_agent.workflows.preference_search import run_preference_search
from rental_search_agent.workflows.state import SearchState
from tests.fixtures.app_harness import fake_scores
from tests.fixtures.sample_data import sample_listings

MODULE = "rental_search_agent.workflows.preference_search."
PREFS = {"location": "Vancouver", "min_bedrooms": "1"}


@pytest.fixture(autouse=True)
def offline_scores_and_clean_runtime():
    with patch("rental_search_agent.preference_apply.score_listings_by_preferences", fake_scores):
        yield
    clear_runtime()


def policy(kind="dev", used=0):
    principal = Principal(kind=kind)
    set_runtime(principal, searches_used=used)
    return CapabilityPolicy(principal=principal, searches_used=used)


def found(n=2):
    return RentalSearchResponse(listings=sample_listings(n), total_count=n)


def run(state=SearchState(), prefs=PREFS, previous=None, **kwargs):
    if "policy" not in kwargs:
        kwargs["policy"] = policy()
    return run_preference_search(state, prefs, previous or {}, **kwargs)


def test_fetch_then_rerank():
    with patch(MODULE + "search", return_value=found()) as search:
        first = run()
        second = run(first.state, previous=PREFS)
    assert search.call_count == 1
    assert (first.status, first.kind, second.status, second.kind) == ("completed", "scrape", "completed", "rerank")
    assert second.state.search_master == first.state.search_master
    assert len(second.state.messages) == len(first.state.messages) + 2


def test_input_state_is_not_changed():
    before = SearchState(messages=[{"role": "system", "content": "s"}], warnings=["old"])
    copy = deepcopy(before)
    with patch(MODULE + "search", return_value=found()):
        run(before)
    assert before == copy


@pytest.mark.parametrize("prefs, kind, used, text, got_kind", [
    ({"location": "", "min_bedrooms": "1"}, "dev", 0, "Enter a location to search.", None),
    (PREFS, "guest", 3, "You've used all 3 free searches", "scrape"),
    ({**PREFS, "location": "Metro Vancouver"}, "guest", 0, "Multi-city metro search", "scrape"),
])
def test_rejected_before_fetching(prefs, kind, used, text, got_kind):
    old = SearchState(display_list=[{"id": "old"}], searches_used=used)
    events = []
    with patch(MODULE + "search") as search:
        out = run(old, prefs, policy=policy(kind, used), progress=lambda *a, **k: events.append(a[:3]))
    search.assert_not_called()
    assert (out.status, out.kind) == ("rejected", got_kind)
    assert out.state.warnings[0].startswith(text)
    assert out.state.display_list == [{"id": "old"}] and out.state.searches_used == used
    assert events[-1] == (STAGE_PREPARE, PHASE_END, False)


@pytest.mark.parametrize("error, warning", [
    (SearchBackendError("source down"), "source down"),
    (RuntimeError("boom"), "Search failed: boom"),
])
def test_failure_keeps_results_and_still_counts(error, warning):
    with patch(MODULE + "search", side_effect=error):
        out = run(SearchState(display_list=[{"id": "old"}]), policy=policy("guest"))
    assert (out.status, out.kind, out.state.warnings) == ("failed", "scrape", [warning])
    assert out.state.display_list == [{"id": "old"}]
    assert out.state.searches_used == get_searches_used() == 1


def test_checkpoints_save_the_charge_then_the_fetched_homes():
    saved = []
    with (
        patch(MODULE + "search", return_value=found()),
        patch(MODULE + "apply_search_preferences", side_effect=KeyboardInterrupt),
        pytest.raises(KeyboardInterrupt),
    ):
        run(policy=policy("guest"), checkpoint=saved.append)
    assert [(s.searches_used, len(s.raw_listings())) for s in saved] == [(1, 0), (1, 2)]


def test_two_runs_at_once_keep_their_own_limits():
    both_searching = Barrier(2, timeout=10)

    def slow_search(_filters):
        both_searching.wait()
        return found()

    def one(kind, used):
        out = run(policy=policy(kind, used), state=SearchState(searches_used=used))
        return out.state.searches_used, get_searches_used(), get_runtime_principal().kind

    with patch(MODULE + "search", side_effect=slow_search), ThreadPoolExecutor(2) as pool:
        guest, dev = pool.submit(one, "guest", 1), pool.submit(one, "dev", 0)
        assert guest.result() == (2, 2, "guest")
        assert dev.result() == (0, 0, "dev")


def test_interrupted_second_search_recovers_the_new_homes_not_the_old():
    with patch(MODULE + "search", return_value=found(1)):
        old = run().state
    saved = []
    burnaby = {**PREFS, "location": "Burnaby"}
    with (
        patch(MODULE + "search", return_value=found(3)),
        patch(MODULE + "apply_search_preferences", side_effect=KeyboardInterrupt),
        pytest.raises(KeyboardInterrupt),
    ):
        run(old, burnaby, previous=PREFS, checkpoint=saved.append)
    assert len(saved[-1].raw_listings()) == 3
    # What was fetched is shown, unranked, so the screen matches the homes on hand.
    assert saved[-1].display_list == saved[-1].master_list == saved[-1].search_master
    assert (saved[-1].display_source, saved[-1].last_sort_by) == ("search", None)
    with patch(MODULE + "search") as search:
        again = run(saved[-1], burnaby, previous=burnaby)
    search.assert_not_called()
    assert (again.kind, len(again.state.display_list)) == ("rerank", 3)


def test_too_many_cities_is_rejected_before_fetching():
    many = format_search_locations(f"City {i}, BC" for i in range(26))
    with patch(MODULE + "search") as search:
        out = run(prefs={**PREFS, "location": many})
    search.assert_not_called()
    assert out.status == "rejected"
    assert "at most 25 cities" in out.state.warnings[0]


def test_every_change_since_the_last_fetch_is_searched_for():
    """A change made in a failed search must still be there when a later one succeeds."""
    with patch(MODULE + "search", return_value=found()) as search:
        first = run().state
        search.side_effect = RuntimeError("boom")
        cheaper = {**PREFS, "budget_max": "2000"}
        failed = run(first, cheaper, previous=PREFS).state
        search.side_effect = None
        bigger = {**cheaper, "min_bedrooms": "2"}
        run(failed, bigger, previous=cheaper)
    filters = search.call_args.args[0]
    assert (filters.price_max, filters.min_bedrooms) == (2000, 2)


def assert_provider_accepts(messages):
    """Each tool call must be answered directly after the message that made it."""
    waiting = []
    for message in messages:
        if message["role"] == "tool":
            assert message["tool_call_id"] in waiting, [m["role"] for m in messages]
            waiting.remove(message["tool_call_id"])
        else:
            assert not waiting, f"{waiting} unanswered before the next {message['role']} message"
            waiting = [call["id"] for call in message.get("tool_calls") or []]
    assert not waiting


def call(id, name):
    return {"id": id, "type": "function", "function": {"name": name, "arguments": "{}"}}


@pytest.mark.parametrize("asked", [
    # The question on its own, with some text.
    [{"role": "assistant", "content": "One thing:", "tool_calls": [call("ask-1", "ask_user")]}],
    # The question in the same message as a tool call that has already finished.
    [{"role": "assistant", "content": "", "tool_calls": [call("t-1", "summarize_listings"), call("ask-1", "ask_user")]},
     {"role": "tool", "tool_call_id": "t-1", "content": "{}"}],
])
def test_searching_while_a_question_waits_keeps_the_conversation_valid(asked):
    ask = {"tool_call_id": "ask-1", "prompt": "Which?", "choices": ["A", "B"]}
    before = SearchState(messages=[{"role": "user", "content": "hi"}, *asked], pending_ask=ask)
    copy = deepcopy(before)
    with patch(MODULE + "search", return_value=found()):
        fetched = run(before).state
        reranked = run(fetched, previous=PREFS).state
    assert before == copy
    assert reranked.pending_ask == ask
    assert reranked.messages[-1]["tool_calls"][0]["id"] == "ask-1"
    assert_provider_accepts(answer_question(reranked, "A").messages)
    assert [m["content"] for m in reranked.messages if m["content"] == "One thing:"] == (
        ["One thing:"] if asked[0]["content"] else []
    )
    assert reranked.last_filters()["location"] == "Vancouver"
    assert len(SearchState(messages=reranked.messages).raw_listings()) == 2


def test_a_run_id_given_by_the_caller_is_kept():
    seen = []

    def search(_filters):
        seen.append(get_run_id())
        return found()

    set_run_id("run-from-the-queue")
    with patch(MODULE + "search", side_effect=search):
        first = run()
        run(first.state, previous=PREFS)
    assert seen == [get_run_id()] == ["run-from-the-queue"]


def test_a_run_id_of_its_own_is_cleared():
    seen = []

    def search(_filters):
        seen.append(get_run_id())
        return found()

    with patch(MODULE + "search", side_effect=search):
        run()
    assert seen[0] and get_run_id() is None
