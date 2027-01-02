"""A search survives being stored as JSON in Postgres."""

import json

from rental_search_agent.db.state_codec import clean_json, compact_messages, state_from_json, state_to_json
from rental_search_agent.workflows.state import SearchState
from tests.fixtures.service_data import ranked_homes, ranking_messages, raw_homes, search_messages, searched_state

LISTING = raw_homes(1)[0]
ASK = {"tool_call_id": "call_1", "payload": {"prompt": "Which city?"}}
CHAT = [
    {"role": "user", "content": "Only homes with a balcony"},
    {"role": "assistant", "content": "", "tool_calls": [{"id": "call_1", "type": "function", "function": {"name": "filter_listings", "arguments": "{}"}}]},
    {"role": "tool", "tool_call_id": "call_1", "content": "{}"},
    {"role": "assistant", "content": "Two homes have one."},
]


def test_round_trip():
    state = SearchState(
        messages=searched_state().messages + CHAT,
        display_list=[LISTING],
        search_master=[LISTING],
        display_source="score",
        last_sort_by="match_score",
        pending_ask=ASK,
        searches_used=2,
        warnings=["One city was missed."],
        fetched_prefs={"location": "Vancouver, BC"},
    )
    assert state_from_json(json.loads(json.dumps(state_to_json(state)))) == state


def test_nothing_stored_is_an_empty_state():
    assert state_from_json(None) == SearchState()


def test_fields_from_another_version_are_ignored():
    assert state_from_json({"searches_used": 3, "gone": 1}) == SearchState(searches_used=3)


def test_what_postgres_cannot_store_is_cleaned():
    bad = {**LISTING, "description": "Bright\x00 suite", "sqft": float("nan"), "lot_size": "\ud800"}
    saved = state_to_json(SearchState(display_list=[bad]))["display_list"][0]
    assert (saved["description"], saved["sqft"], saved["lot_size"]) == ("Bright suite", None, "")


def test_cleaning_reaches_every_depth_and_leaves_the_rest():
    assert clean_json({"a\x00": [{"b": (float("inf"), 1.5, True, "é🏠", None)}]}) == {"a": [{"b": [None, 1.5, True, "é🏠", None]}]}


def test_only_the_newest_form_search_and_ranking_are_kept():
    searches = [raw_homes(n) for n in (1, 2, 3)]
    messages = []
    for turn, homes in enumerate(searches):
        messages += [*search_messages(homes), *ranking_messages(ranked_homes(homes)), {**CHAT[0], "content": f"chat {turn}"}]
    messages += [*CHAT, *ranking_messages(ranked_homes(searches[-1]))]
    before = SearchState(messages=messages)
    after = SearchState(messages=compact_messages(messages))

    ids = [call["id"].split("-")[0] for m in after.messages for call in m.get("tool_calls") or []]
    assert ids == ["search", "call_1", "apply"]
    assert [m for m in after.messages if m["role"] == "user"] == [m for m in messages if m["role"] == "user"]
    assert all(m in after.messages for m in CHAT)
    answers = [m["tool_call_id"] for m in after.messages if m["role"] == "tool"]
    assert len(answers) == 3
    assert after.raw_listings() == before.raw_listings() == searches[-1]
    assert after.last_filters() == before.last_filters()


def test_a_search_made_in_chat_is_never_removed():
    chat_search = json.loads(json.dumps(search_messages(raw_homes(2))).replace("search-", "call_"))
    messages = [*chat_search, *search_messages(raw_homes(1)), *search_messages(raw_homes(3))]
    assert compact_messages(messages) == [*chat_search, *messages[-2:]]
