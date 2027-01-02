"""A search survives being stored as JSON in Postgres."""

import json

from rental_search_agent import client
from rental_search_agent.db.state_codec import clean_json, compact_messages, state_from_json, state_to_json, without_trips
from rental_search_agent.workflows.state import SearchState
from tests.fixtures.conversation import calls, found
from tests.fixtures.service_data import RULE, ranked_homes, ranking_messages, raw_homes, search_messages, searched_state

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


ANSWERS = (
    client._get_current_listings_from_messages,
    client._get_master_listings_from_messages,
    client._get_enriched_master_from_messages,
    client._get_active_search_criteria_from_messages,
    client._get_parsed_proximity_rules_from_messages,
    client.get_last_rental_search_filters,
    client._infer_last_sort_by,
    client._infer_display_source_from_messages,
)
SEARCH = {"filters": {"location": "Burnaby, BC", "min_bedrooms": 1}}


def _conversation() -> list[dict]:
    """A form search, then two in chat with everything the assistant can do to the homes."""
    one, two, three = raw_homes(2), raw_homes(3), [{**h, "id": f"b-{h['id']}"} for h in raw_homes(3)]
    return [
        *searched_state().messages,
        CHAT[0],
        *calls(("rental_search", SEARCH, found(one, failed_locations=[{"location": "Surrey"}]))),
        *ranking_messages(ranked_homes(one)),
        *calls(("filter_listings", {"price_max": 2600, "sort_by": "price"}, found(one[:1]))),
        *calls(("summarize_listings", {}, {"total_count": 1}), text="One is left."),
        *calls(("rental_search", SEARCH, found(two)), ("rental_search", SEARCH, found(three))),
        *calls(("parse_proximity_preferences", {"proximity_text": "x"}, {"rules": [RULE]})),
        *calls(("enrich_listings_with_proximity", {"rules": [RULE]}, found(ranked_homes(two + three)))),
        *calls(("score_listings_by_preferences", {"preferences_text": "quiet"}, found(ranked_homes(two + three)))),
        *calls(("filter_listings", {"price_max": 2700}, found(ranked_homes(two + three)[:4]))),
        *calls(("filter_listings", {"min_sqft": 9}, {"error": "No."})),
        {"role": "assistant", "content": "Four fit."},
    ]


def test_the_agent_reads_the_same_from_a_compacted_conversation():
    messages = _conversation()
    for end in range(len(messages) + 1):  # wherever it is saved
        if end < len(messages) and messages[end]["role"] == "tool":
            continue
        before, after = messages[:end], compact_messages(messages[:end])
        for answer in ANSWERS:
            assert answer(after) == answer(before), (answer.__name__, end)
        assert compact_messages(after) == after


def test_a_long_conversation_keeps_each_home_three_times_at_most():
    messages = _conversation()
    after = compact_messages(messages)
    text = "".join(m["content"] for m in after if m["role"] == "tool")
    assert (text.count('"id": "b-mls-1"'), text.count('"id": "mls-1"')) == (3, 3)  # fetched, ranked, shown
    replaced = [json.loads(m["content"]) for m in after if "replaced" in (m.get("content") or "")]
    assert {"replaced": True, "total_count": 2, "failed_locations": [{"location": "Surrey"}]} in replaced
    assert [m for m in after if m["role"] == "user" or (m["role"] == "assistant" and m["content"])] == [
        m for m in messages if m["role"] == "user" or (m["role"] == "assistant" and m["content"])
    ]


def test_every_call_still_has_its_answer():
    after = compact_messages(_conversation())
    asked = [call["id"] for m in after for call in m.get("tool_calls") or []]
    assert sorted(asked) == sorted(m["tool_call_id"] for m in after if m["role"] == "tool")


def test_a_ranking_beside_a_question_keeps_the_question():
    """When the assistant searches and asks at once, the ranking is put in the same message."""
    asking = calls(("rental_search", SEARCH, found(raw_homes(2))), ("ask_user", {"prompt": "Which?"}, {"answer": "A"}))
    ranking = ranking_messages(ranked_homes(raw_homes(2)))
    asking[0]["tool_calls"].insert(1, ranking[0]["tool_calls"][0])
    asking.insert(2, ranking[1])
    after = compact_messages([*asking, *searched_state().messages])
    assert [c["function"]["name"] for c in after[0]["tool_calls"]] == ["rental_search", "ask_user"]
    assert [m["tool_call_id"] for m in after[1:3]] == [c["id"] for c in after[0]["tool_calls"]]


def test_no_trip_is_left_in_the_conversation():
    homes = ranked_homes(raw_homes(2))
    messages = [
        *_conversation(),
        *calls(("analyze_listing_preferences", {"listing": homes[0]}, {"key_matches": ["23 min to work"], "score": 1})),
        *CHAT,
    ]
    after = without_trips(messages)
    text = json.dumps(after)
    assert not [word for word in ("23 min", "duration_min", "distance_km") if word in text]
    assert len(after) == len(messages) and after[-4:] == CHAT
    assert "40" in json.dumps(client._get_parsed_proximity_rules_from_messages(after))  # what was asked for stays
    assert "23 min" in json.dumps(messages)
