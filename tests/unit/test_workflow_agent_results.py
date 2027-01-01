"""Chat messages going in, and an assistant turn's results coming out."""

import json

import pytest

from rental_search_agent.workflows.agent_results import (
    answer_question,
    append_user_message,
    apply_agent_result,
    refresh_system_message,
)
from rental_search_agent.workflows.state import SearchState

ASK = {"tool_call_id": "ask-1", "prompt": "Which?", "choices": ["A", "B"]}
OLD = SearchState(display_list=[{"id": "old"}], master_list=[{"id": "old"}], search_master=[{"id": "raw"}],
                  display_source="score", last_sort_by="match_score")


def test_system_message_is_replaced_not_added():
    messages = [{"role": "system", "content": "x"}, {"role": "user", "content": "hi"}]
    out = refresh_system_message(messages, {"location": "Burnaby"})
    assert [m["role"] for m in out] == ["system", "user"]
    assert "location = 'Burnaby'" in out[0]["content"]
    assert messages[0]["content"] == "x"
    assert refresh_system_message([], {})[0]["role"] == "system"


def test_message_is_added_without_changing_the_input():
    before = SearchState(messages=[{"role": "system", "content": "s"}])
    out = append_user_message(before, "hello")
    assert out.messages[-1] == {"role": "user", "content": "hello"}
    assert len(before.messages) == 1


@pytest.mark.parametrize("multiple, answer, content", [
    (False, "A", {"answer": "A"}), (False, None, {"answer": ""}),
    (True, ["A", "B"], {"selected": ["A", "B"]}), (True, "A", {"selected": ["A"]}), (True, None, {"selected": []}),
])
def test_answer_becomes_the_tool_result(multiple, answer, content):
    out = answer_question(SearchState(pending_ask={**ASK, "allow_multiple": multiple}), answer)
    assert out.pending_ask is None
    assert (out.messages[-1]["role"], out.messages[-1]["tool_call_id"]) == ("tool", "ask-1")
    assert json.loads(out.messages[-1]["content"]) == content


def test_message_is_refused_while_a_question_waits():
    with pytest.raises(ValueError, match="Answer the question first"):
        append_user_message(SearchState(pending_ask=ASK), "hello")


def test_answer_needs_a_question():
    with pytest.raises(ValueError, match="no question"):
        answer_question(SearchState(), "A")


def test_turn_without_listing_changes_keeps_the_results():
    messages = [{"role": "assistant", "content": "Hi"}]
    for listing_state in (None, {"display_source": None, "display_list": []}):
        out = apply_agent_result(OLD, messages=messages, listing_state=listing_state, ask_user_payload=None)
        assert out.messages == messages
        assert (out.display_list, out.search_master, out.last_sort_by) == ([{"id": "old"}], [{"id": "raw"}], "match_score")


def test_new_results_replace_the_old_ones_even_when_empty():
    new = {"display_list": [], "master_list": None, "search_master": [{"id": "n"}],
           "display_source": "filter", "last_sort_by": None}
    out = apply_agent_result(OLD, messages=[], listing_state=new, ask_user_payload=ASK)
    assert (out.display_list, out.master_list, out.search_master) == ([], [], [{"id": "n"}])
    assert (out.display_source, out.last_sort_by, out.pending_ask) == ("filter", None, ASK)


def test_new_homes_remember_the_preferences_saved_at_the_time():
    prefs = {"location": "Burnaby", "min_bedrooms": "1", "name": "Ada"}
    new = {"display_source": "search", "display_list": [{"id": "n"}], "search_master": [{"id": "n"}],
           "fetched": True}
    out = apply_agent_result(OLD, messages=[], listing_state=new, ask_user_payload=None, saved_prefs=prefs)
    assert out.fetched_prefs["location"] == "Burnaby"
    assert "name" not in out.fetched_prefs
    same = {**new, "search_master": OLD.search_master}  # fetched again, and nothing had changed
    out = apply_agent_result(OLD, messages=[], listing_state=same, ask_user_payload=None, saved_prefs=prefs)
    assert out.fetched_prefs["location"] == "Burnaby"
    kept = {**new, "fetched": False}
    out = apply_agent_result(OLD, messages=[], listing_state=kept, ask_user_payload=None, saved_prefs=prefs)
    assert out.fetched_prefs is None
