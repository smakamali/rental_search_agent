"""Unit tests for client.run_agent_step LLM loop."""

import json
from unittest.mock import MagicMock, patch

import pytest

from rental_search_agent.client import run_agent_step, run_agent_step_events
from rental_search_agent.models import RentalSearchResponse
from tests.fixtures.sample_data import sample_available_slots, sample_listing, sample_listings


# ---------------------------------------------------------------------------
# Helpers to build mock OpenAI responses
# ---------------------------------------------------------------------------

def _make_final_reply(content: str = "Here are the results.") -> MagicMock:
    """LLM returns a plain assistant message with no tool calls."""
    msg = MagicMock()
    msg.content = content
    msg.tool_calls = None
    choice = MagicMock()
    choice.message = msg
    resp = MagicMock()
    resp.choices = [choice]
    return resp


def _make_multi_tool_call_reply(calls: list[tuple[str, dict, str]]) -> MagicMock:
    """LLM returns a response requesting several tool calls in one round."""
    tcs = []
    for name, arguments, call_id in calls:
        tc = MagicMock()
        tc.id = call_id
        tc.function.name = name
        tc.function.arguments = json.dumps(arguments)
        tcs.append(tc)
    msg = MagicMock()
    msg.content = ""
    msg.tool_calls = tcs
    choice = MagicMock()
    choice.message = msg
    resp = MagicMock()
    resp.choices = [choice]
    return resp


def _make_tool_call_reply(name: str, arguments: dict, call_id: str = "call-1") -> MagicMock:
    """LLM returns a response requesting one tool call."""
    return _make_multi_tool_call_reply([(name, arguments, call_id)])


def _make_client(*responses) -> tuple[MagicMock, str]:
    """Build a mock OpenAI client that returns the given responses in sequence."""
    mock_client = MagicMock()
    mock_client.chat.completions.create.side_effect = list(responses)
    return mock_client, "gpt-4o-mini"


def _base_messages():
    return [{"role": "system", "content": "You are a rental search assistant."}]


# ---------------------------------------------------------------------------
# Tests: final reply (no tool calls)
# ---------------------------------------------------------------------------

class TestRunAgentStepFinalReply:
    def test_final_reply_returns_messages_and_none_payload(self):
        client, model = _make_client(_make_final_reply("Hello!"))
        messages = _base_messages() + [{"role": "user", "content": "Hi"}]

        updated, payload, _ = run_agent_step(client, model, messages)

        assert payload is None
        assert updated[-1]["role"] == "assistant"
        assert updated[-1]["content"] == "Hello!"

    def test_final_reply_appends_to_existing_messages(self):
        client, model = _make_client(_make_final_reply("Done."))
        messages = _base_messages() + [{"role": "user", "content": "Search for 2 beds"}]

        updated, _, _ = run_agent_step(client, model, messages)

        assert len(updated) == len(messages) + 1
        assert updated[-1]["content"] == "Done."


# ---------------------------------------------------------------------------
# Tests: tool call → execute → continue to final reply
# ---------------------------------------------------------------------------

class TestRunAgentStepToolCall:
    def test_single_tool_call_executed_and_result_in_messages(self):
        """LLM calls rental_search → result appended → LLM returns final reply."""
        sample_resp = RentalSearchResponse(listings=[sample_listing()], total_count=1)
        tool_call = _make_tool_call_reply(
            "rental_search",
            {"filters": {"min_bedrooms": 2, "location": "Vancouver"}},
        )
        final = _make_final_reply("Found 1 listing.")

        with (
            patch("rental_search_agent.client.search", return_value=sample_resp),
            patch("rental_search_agent.client._load_preferences_from_file", return_value={}),
        ):
            client, model = _make_client(tool_call, final)
            messages = _base_messages() + [{"role": "user", "content": "Find 2 bed"}]
            updated, payload, _ = run_agent_step(client, model, messages)

        assert payload is None
        roles = [m["role"] for m in updated]
        assert "tool" in roles
        # Last message is the final assistant reply
        assert updated[-1]["role"] == "assistant"
        assert updated[-1]["content"] == "Found 1 listing."

    def test_tool_result_is_valid_json(self):
        """Tool result messages always contain valid JSON content."""
        sample_resp = RentalSearchResponse(listings=[sample_listing()], total_count=1)
        tool_call = _make_tool_call_reply(
            "rental_search",
            {"filters": {"min_bedrooms": 2, "location": "Vancouver"}},
        )
        final = _make_final_reply("Done.")

        with (
            patch("rental_search_agent.client.search", return_value=sample_resp),
            patch("rental_search_agent.client._load_preferences_from_file", return_value={}),
        ):
            client, model = _make_client(tool_call, final)
            messages = _base_messages() + [{"role": "user", "content": "Find 2 bed"}]
            updated, _, _ = run_agent_step(client, model, messages)

        tool_msgs = [m for m in updated if m.get("role") == "tool"]
        assert len(tool_msgs) >= 1
        for tm in tool_msgs:
            parsed = json.loads(tm["content"])
            assert isinstance(parsed, (dict, list))

    def test_two_rental_search_calls_in_one_batch_merge_master_list(self):
        """If the model still emits one rental_search per city in the same round,
        the client must merge masters instead of keeping only the last city."""
        van = RentalSearchResponse(
            listings=[sample_listing(id="van-1", address="Vancouver")],
            total_count=1,
        )
        burn = RentalSearchResponse(
            listings=[sample_listing(id="burn-1", address="Burnaby")],
            total_count=1,
        )

        def _search(filters):
            loc = filters.location if isinstance(filters.location, str) else filters.location[0]
            return van if "Vancouver" in loc else burn

        tool_call = _make_multi_tool_call_reply(
            [
                ("rental_search", {"filters": {"min_bedrooms": 2, "location": "Vancouver, BC"}}, "c1"),
                ("rental_search", {"filters": {"min_bedrooms": 2, "location": "Burnaby, BC"}}, "c2"),
            ]
        )
        final = _make_final_reply("Combined.")
        with patch("rental_search_agent.client.search", side_effect=_search), patch(
            "rental_search_agent.client._load_preferences_from_file", return_value={}
        ):
            client, model = _make_client(tool_call, final)
            messages = _base_messages() + [{"role": "user", "content": "Search Vancouver and Burnaby"}]
            _updated, _payload, listing_state = run_agent_step(client, model, messages)

        assert listing_state is not None
        ids = [lst["id"] for lst in listing_state["master_list"]]
        assert ids == ["van-1", "burn-1"]
        assert listing_state["display_list"] == listing_state["master_list"]
        assert [lst["id"] for lst in listing_state["search_master"]] == ["van-1", "burn-1"]


class TestPostSearchPreferencePipeline:
    def test_injects_apply_search_preferences_after_rental_search(self):
        sample_resp = RentalSearchResponse(listings=[sample_listing()], total_count=1)
        scored = [sample_listing().model_dump() | {"match_score": 0.9, "rank": 1}]
        tool_call = _make_tool_call_reply(
            "rental_search",
            {"filters": {"min_bedrooms": 2, "location": "Vancouver"}},
        )
        final = _make_final_reply("Found 1 listing.")
        from rental_search_agent.preference_apply import ApplyPreferencesResult

        fake = ApplyPreferencesResult(
            listings=scored,
            last_sort_by="match_score",
            display_source="score",
            applied=True,
        )
        with (
            patch("rental_search_agent.client.search", return_value=sample_resp),
            patch("rental_search_agent.client.apply_search_preferences", return_value=fake),
            patch("rental_search_agent.client.pipeline_needed", return_value=True),
        ):
            client, model = _make_client(tool_call, final)
            messages = _base_messages() + [{"role": "user", "content": "Find 2 bed"}]
            updated, payload, listing_state = run_agent_step(client, model, messages)

        assert payload is None
        apply_names = []
        for m in updated:
            if m.get("role") == "assistant":
                for tc in m.get("tool_calls") or []:
                    apply_names.append((tc.get("function") or {}).get("name"))
        assert "apply_search_preferences" in apply_names
        assert listing_state["display_list"][0]["match_score"] == 0.9
        assert listing_state["last_sort_by"] == "match_score"
        assert listing_state["display_source"] == "score"
        assert listing_state["search_master"][0]["id"] == sample_listing().id
        assert listing_state["search_master"][0].get("match_score") != 0.9

    def test_ask_user_same_batch_still_injects_apply(self):
        sample_resp = RentalSearchResponse(listings=[sample_listing()], total_count=1)
        scored = [sample_listing().model_dump() | {"match_score": 0.8, "rank": 1}]
        tool_call = _make_multi_tool_call_reply(
            [
                ("rental_search", {"filters": {"min_bedrooms": 2, "location": "Vancouver"}}, "c-search"),
                ("ask_user", {"prompt": "Look good?", "choices": ["Yes", "No"]}, "c-ask"),
            ]
        )
        from rental_search_agent.preference_apply import ApplyPreferencesResult

        fake = ApplyPreferencesResult(
            listings=scored,
            last_sort_by="match_score",
            display_source="score",
            applied=True,
        )
        with (
            patch("rental_search_agent.client.search", return_value=sample_resp),
            patch("rental_search_agent.client.apply_search_preferences", return_value=fake),
            patch("rental_search_agent.client.pipeline_needed", return_value=True),
        ):
            client, model = _make_client(tool_call)
            messages = _base_messages() + [{"role": "user", "content": "Find 2 bed"}]
            updated, payload, listing_state = run_agent_step(client, model, messages)

        assert payload is not None
        assistant = next(m for m in updated if m.get("role") == "assistant" and m.get("tool_calls"))
        names = [(tc.get("function") or {}).get("name") for tc in assistant["tool_calls"]]
        assert names.index("apply_search_preferences") < names.index("ask_user")
        assert listing_state["display_list"][0]["match_score"] == 0.8
        apply_tools = [
            m for m in updated if m.get("role") == "tool" and "match_score" in (m.get("content") or "")
        ]
        assert apply_tools

    def test_same_batch_score_tool_skips_stale_apply_inject(self):
        sample_resp = RentalSearchResponse(listings=[sample_listing()], total_count=1)
        scored = [sample_listing().model_dump() | {"match_score": 0.5, "rank": 1}]
        tool_call = _make_multi_tool_call_reply(
            [
                ("rental_search", {"filters": {"min_bedrooms": 2, "location": "Vancouver"}}, "c-search"),
                (
                    "score_listings_by_preferences",
                    {"listings": [], "preferences_text": "balcony"},
                    "c-score",
                ),
            ]
        )
        final = _make_final_reply("Ranked.")
        from rental_search_agent.preference_apply import ApplyPreferencesResult

        fake = ApplyPreferencesResult(
            listings=scored,
            last_sort_by="match_score",
            display_source="score",
            applied=True,
        )
        with (
            patch("rental_search_agent.client.search", return_value=sample_resp),
            patch("rental_search_agent.client.apply_search_preferences", return_value=fake),
            patch("rental_search_agent.client.pipeline_needed", return_value=True),
            patch(
                "rental_search_agent.client.do_score_listings_by_preferences",
                return_value=scored,
            ),
        ):
            client, model = _make_client(tool_call, final)
            messages = _base_messages() + [{"role": "user", "content": "Find 2 bed"}]
            updated, _, _ = run_agent_step(client, model, messages)

        apply_after_search = [
            m
            for m in updated
            if m.get("role") == "assistant"
            and any(
                (tc.get("function") or {}).get("name") == "apply_search_preferences"
                for tc in (m.get("tool_calls") or [])
            )
            and not any(
                (tc.get("function") or {}).get("name") == "rental_search"
                for tc in (m.get("tool_calls") or [])
            )
        ]
        assert apply_after_search == []

    def test_skips_injection_when_pipeline_not_needed(self):
        sample_resp = RentalSearchResponse(listings=[sample_listing()], total_count=1)
        tool_call = _make_tool_call_reply(
            "rental_search",
            {"filters": {"min_bedrooms": 2, "location": "Vancouver"}},
        )
        final = _make_final_reply("Found 1 listing.")
        with (
            patch("rental_search_agent.client.search", return_value=sample_resp),
            patch("rental_search_agent.client.pipeline_needed", return_value=False),
        ):
            client, model = _make_client(tool_call, final)
            messages = _base_messages() + [{"role": "user", "content": "Find 2 bed"}]
            updated, _, listing_state = run_agent_step(client, model, messages)

        apply_names = []
        for m in updated:
            if m.get("role") == "assistant":
                for tc in m.get("tool_calls") or []:
                    apply_names.append((tc.get("function") or {}).get("name"))
        assert "apply_search_preferences" not in apply_names
        assert listing_state["display_source"] == "search"


def test_the_model_may_be_shown_less_than_the_tools_read():
    home = sample_listing(id="mls-1", description="Cats welcome.").model_dump()
    found = {"role": "tool", "tool_call_id": "s-1", "content": json.dumps({"listings": [home]})}
    search = {"id": "s-1", "type": "function", "function": {"name": "rental_search", "arguments": "{}"}}
    messages = [*_base_messages(), {"role": "assistant", "content": "", "tool_calls": [search]}, found]
    client, model = _make_client(
        _make_tool_call_reply("analyze_listing_preferences", {"listing": {"id": "mls-1"}, "preferences_text": "cats"}),
        _make_final_reply("Yes."),
    )
    with patch("rental_search_agent.client.do_analyze_listing_against_preferences", return_value={}) as analyze:
        *_, done = run_agent_step_events(client, model, messages, stream=False, shown=lambda sent: sent[:1])
    assert [len(c.kwargs["messages"]) for c in client.chat.completions.create.call_args_list] == [1, 1]
    assert analyze.call_args.args[0]["description"] == "Cats welcome."
    assert done["messages"][:3] == messages


# ---------------------------------------------------------------------------
# Tests: ask_user pauses the loop
# ---------------------------------------------------------------------------

class TestRunAgentStepAskUser:
    def test_ask_user_returns_payload_and_pauses(self):
        """When LLM calls ask_user, run_agent_step returns (messages, payload, listing_state) immediately."""
        tool_call = _make_tool_call_reply(
            "ask_user",
            {"prompt": "Which listing?", "choices": ["[1] 123 Main", "[2] 456 Oak"], "allow_multiple": False},
        )
        client, model = _make_client(tool_call)
        messages = _base_messages() + [{"role": "user", "content": "Show listings"}]

        updated, payload, _ = run_agent_step(client, model, messages)

        assert payload is not None
        assert payload["prompt"] == "Which listing?"
        assert payload["choices"] == ["[1] 123 Main", "[2] 456 Oak"]
        assert payload["allow_multiple"] is False
        assert "tool_call_id" in payload

    def test_ask_user_payload_contains_tool_call_id(self):
        tool_call = _make_tool_call_reply(
            "ask_user",
            {"prompt": "Confirm?", "choices": ["Yes", "No"], "allow_multiple": False},
            call_id="call-ask-123",
        )
        client, model = _make_client(tool_call)
        messages = _base_messages() + [{"role": "user", "content": "Go ahead"}]

        _, payload, _ = run_agent_step(client, model, messages)

        assert payload["tool_call_id"] == "call-ask-123"

    @pytest.mark.parametrize("later", ["summarize_listings", "ask_user"])
    def test_calls_after_a_question_are_dropped(self, later):
        """Nobody answers them, and a provider refuses a conversation with an unanswered call."""
        ask = {"prompt": "Which city?", "choices": ["Vancouver", "Burnaby"]}
        reply = _make_multi_tool_call_reply(
            [("summarize_listings", {}, "c-1"), ("ask_user", ask, "c-ask"), (later, ask, "c-later")]
        )
        client, model = _make_client(reply)
        updated, payload, _ = run_agent_step(client, model, [*_base_messages(), {"role": "user", "content": "Homes"}])
        assert payload["tool_call_id"] == "c-ask"
        assert [c["id"] for m in updated for c in m.get("tool_calls") or []] == ["c-1", "c-ask"]
        assert [m["tool_call_id"] for m in updated if m["role"] == "tool"] == ["c-1"]

    def test_messages_before_ask_user_are_included(self):
        """Messages returned alongside ask_user payload include the assistant tool_calls message."""
        tool_call = _make_tool_call_reply(
            "ask_user",
            {"prompt": "Choose?", "choices": ["A", "B"], "allow_multiple": False},
        )
        client, model = _make_client(tool_call)
        messages = _base_messages() + [{"role": "user", "content": "help"}]

        updated, payload, _ = run_agent_step(client, model, messages)

        assert payload is not None
        # The updated messages should include the assistant message that issued the tool call
        assistant_msgs = [m for m in updated if m.get("role") == "assistant" and m.get("tool_calls")]
        assert len(assistant_msgs) == 1

    def test_ask_user_alone_in_its_turn_preserves_display_source_from_earlier_turn(self):
        """Regression test: models that never batch more than one tool call per LLM turn (e.g.
        gemini-3.8-flash) pause on ask_user as the *sole* tool call of a fresh run_agent_step
        invocation, in a later turn than the filter/score/search call that actually set the
        displayed listings. Before the fix, listing_state["display_source"] was built from a
        round-local variable that resets to None every turn, so it went None as soon as any
        non-display tool (like ask_user) became the most recent call — causing the Streamlit UI
        to skip updating (and eventually show no) results table/map after the agent asked to
        proceed with booking. display_source must instead be reconstructed from the full message
        history so it still reports the last display-setting tool ("filter" here)."""
        listings = [l.model_dump() for l in sample_listings(2)]

        # History from an *earlier*, already-completed run_agent_step call: a filter_listings
        # result is the most recent display-setting tool in history.
        history = _base_messages() + [
            {"role": "user", "content": "2 bed in Vancouver"},
            {
                "role": "assistant", "content": "",
                "tool_calls": [{"id": "tc-filter", "type": "function", "function": {"name": "filter_listings", "arguments": "{}"}}],
            },
            {"role": "tool", "tool_call_id": "tc-filter", "content": json.dumps({"listings": listings, "total_count": 2})},
        ]

        # A *new* run_agent_step invocation (e.g. after the user answered a previous ask_user
        # form) whose first and only LLM tool call this turn is ask_user.
        tool_call = _make_tool_call_reply(
            "ask_user",
            {"prompt": "Book a viewing?", "choices": ["Yes", "No"], "allow_multiple": False},
        )
        client, model = _make_client(tool_call)

        _, payload, listing_state = run_agent_step(client, model, history)

        assert payload is not None
        assert listing_state is not None
        assert listing_state["display_source"] == "filter"
        assert listing_state["display_list"] == listings


# ---------------------------------------------------------------------------
# Tests: filter_listings corpus (current vs master)
# ---------------------------------------------------------------------------

class TestRunAgentStepFilterSource:
    def test_filter_listings_keeps_enrichment_from_full_scrape(self):
        """Reductive filter on the current (enriched) set keeps proximity fields."""
        raw_listings = [
            sample_listing(id="e-1", bedrooms=2).model_dump(),
            sample_listing(id="e-2", bedrooms=1).model_dump(),
        ]
        enriched_listings = [
            raw_listings[0] | {
                "proximity": {
                    "Downtown Vancouver|drive": {"distance_km": 5.0, "duration_min": 10.0}
                }
            },
            raw_listings[1] | {"proximity": {"Downtown Vancouver|drive": None}},
        ]

        messages = _base_messages() + [
            {"role": "user", "content": "Search"},
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [{"id": "tc1", "type": "function", "function": {"name": "rental_search", "arguments": "{}"}}],
            },
            {"role": "tool", "tool_call_id": "tc1", "content": json.dumps({"listings": raw_listings, "total_count": 2})},
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [{"id": "tc2", "type": "function", "function": {"name": "enrich_listings_with_proximity", "arguments": "{}"}}],
            },
            {"role": "tool", "tool_call_id": "tc2", "content": json.dumps({"listings": enriched_listings, "total_count": 2})},
        ]

        tool_call = _make_tool_call_reply(
            "filter_listings",
            {"min_bedrooms": 2},
            call_id="tc3",
        )
        final = _make_final_reply("Filtered.")

        client, model = _make_client(tool_call, final)
        updated, payload, _ = run_agent_step(client, model, messages)

        assert payload is None
        filter_result = None
        for m in updated:
            if m.get("role") == "tool" and m.get("tool_call_id") == "tc3":
                filter_result = json.loads(m["content"])
                break
        assert filter_result is not None
        assert filter_result["total_count"] == 1
        assert filter_result["listings"][0]["id"] == "e-1"
        assert filter_result["listings"][0]["proximity"]

    def test_reductive_filter_does_not_restore_apply_dropped_listings(self):
        """Narrowing from the display set must not resurrect apply-dropped rows."""
        raw_listings = [
            sample_listing(id="kept", bedrooms=2, price=2000.0).model_dump(),
            sample_listing(id="dropped", bedrooms=2, price=4000.0).model_dump(),
            sample_listing(id="three_bed", bedrooms=3, price=2500.0).model_dump(),
        ]
        applied = [
            (raw_listings[0] | {"match_score": 0.9}),
            (raw_listings[2] | {"match_score": 0.8}),
        ]
        search_args = json.dumps(
            {"filters": {"min_bedrooms": 2, "max_bedrooms": 3, "location": "Vancouver, BC"}}
        )
        messages = _base_messages() + [
            {"role": "user", "content": "Search"},
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "tc1",
                        "type": "function",
                        "function": {"name": "rental_search", "arguments": search_args},
                    }
                ],
            },
            {
                "role": "tool",
                "tool_call_id": "tc1",
                "content": json.dumps({"listings": raw_listings, "total_count": 3}),
            },
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "tc2",
                        "type": "function",
                        "function": {
                            "name": "apply_search_preferences",
                            "arguments": "{}",
                        },
                    }
                ],
            },
            {
                "role": "tool",
                "tool_call_id": "tc2",
                "content": json.dumps({"listings": applied, "total_count": 2}),
            },
        ]
        tool_call = _make_tool_call_reply(
            "filter_listings",
            {"max_bedrooms": 2},
            call_id="tc3",
        )
        final = _make_final_reply("Narrowed.")
        client, model = _make_client(tool_call, final)
        updated, payload, _ = run_agent_step(client, model, messages)
        assert payload is None
        filter_result = None
        for m in updated:
            if m.get("role") == "tool" and m.get("tool_call_id") == "tc3":
                filter_result = json.loads(m["content"])
                break
        assert filter_result is not None
        ids = {lst["id"] for lst in filter_result["listings"]}
        assert ids == {"kept"}
        assert filter_result["listings"][0]["match_score"] == 0.9

    def test_filter_listings_can_restore_listings_dropped_by_apply(self):
        """Clearing proximity (empty rules) re-filters from the full scrape."""
        raw_listings = [
            sample_listing(id="cheap", bedrooms=2, price=2000.0).model_dump(),
            sample_listing(id="steep", bedrooms=2, price=4000.0).model_dump(),
        ]
        applied = [
            raw_listings[0] | {"match_score": 0.9},
        ]
        messages = _base_messages() + [
            {"role": "user", "content": "Search"},
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "tc1",
                        "type": "function",
                        "function": {"name": "rental_search", "arguments": "{}"},
                    }
                ],
            },
            {
                "role": "tool",
                "tool_call_id": "tc1",
                "content": json.dumps({"listings": raw_listings, "total_count": 2}),
            },
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "tc2",
                        "type": "function",
                        "function": {
                            "name": "apply_search_preferences",
                            "arguments": "{}",
                        },
                    }
                ],
            },
            {
                "role": "tool",
                "tool_call_id": "tc2",
                "content": json.dumps({"listings": applied, "total_count": 1}),
            },
        ]
        tool_call = _make_tool_call_reply(
            "filter_listings",
            {"proximity_rules": []},
            call_id="tc3",
        )
        final = _make_final_reply("Relaxed.")
        client, model = _make_client(tool_call, final)
        updated, payload, _ = run_agent_step(client, model, messages)
        assert payload is None
        filter_result = None
        for m in updated:
            if m.get("role") == "tool" and m.get("tool_call_id") == "tc3":
                filter_result = json.loads(m["content"])
                break
        assert filter_result is not None
        ids = {lst["id"] for lst in filter_result["listings"]}
        assert ids == {"cheap", "steep"}
        cheap = next(lst for lst in filter_result["listings"] if lst["id"] == "cheap")
        assert cheap["match_score"] == 0.9

    def test_filter_outside_scrape_bounds_errors_instead_of_master_widen(self):
        """Lowering min beds below the scrape must not restore 3BR from master."""
        raw_listings = [
            sample_listing(id="two", bedrooms=2).model_dump(),
            sample_listing(id="three", bedrooms=3).model_dump(),
        ]
        applied = [raw_listings[0] | {"match_score": 0.9}]
        search_args = json.dumps(
            {
                "filters": {
                    "min_bedrooms": 2,
                    "max_bedrooms": 3,
                    "location": "Vancouver, BC",
                }
            }
        )
        messages = _base_messages() + [
            {"role": "user", "content": "Search"},
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "tc1",
                        "type": "function",
                        "function": {"name": "rental_search", "arguments": search_args},
                    }
                ],
            },
            {
                "role": "tool",
                "tool_call_id": "tc1",
                "content": json.dumps({"listings": raw_listings, "total_count": 2}),
            },
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "tc2",
                        "type": "function",
                        "function": {
                            "name": "apply_search_preferences",
                            "arguments": "{}",
                        },
                    }
                ],
            },
            {
                "role": "tool",
                "tool_call_id": "tc2",
                "content": json.dumps({"listings": applied, "total_count": 1}),
            },
        ]
        tool_call = _make_tool_call_reply(
            "filter_listings",
            {"min_bedrooms": 1, "max_bedrooms": 2},
            call_id="tc3",
        )
        final = _make_final_reply("Need a new search.")
        client, model = _make_client(tool_call, final)
        updated, payload, _ = run_agent_step(client, model, messages)
        assert payload is None
        filter_result = None
        for m in updated:
            if m.get("role") == "tool" and m.get("tool_call_id") == "tc3":
                filter_result = json.loads(m["content"])
                break
        assert filter_result is not None
        assert "error" in filter_result
        assert "rental_search" in filter_result["error"]
        assert "listings" not in filter_result


class TestFilterListingsUsesMaster:
    def test_sort_only_uses_current(self):
        from rental_search_agent.client import filter_listings_uses_master

        assert filter_listings_uses_master(
            {"sort_by": "price", "ascending": True},
            {"max_bedrooms": 3, "min_bedrooms": 2},
        ) is False

    def test_tighter_max_beds_uses_current(self):
        from rental_search_agent.client import filter_listings_uses_master

        assert filter_listings_uses_master(
            {"max_bedrooms": 2},
            {"min_bedrooms": 2, "max_bedrooms": 3},
        ) is False

    def test_looser_max_beds_uses_master(self):
        from rental_search_agent.client import filter_listings_uses_master

        assert filter_listings_uses_master(
            {"max_bedrooms": 3},
            {"min_bedrooms": 2, "max_bedrooms": 2},
        ) is True

    def test_empty_proximity_rules_uses_master(self):
        from rental_search_agent.client import filter_listings_uses_master

        assert filter_listings_uses_master({"proximity_rules": []}, {}) is True

    def test_broader_categories_uses_master(self):
        from rental_search_agent.client import filter_listings_uses_master

        assert filter_listings_uses_master(
            {"house_categories": ["Apartment", "House"]},
            {"house_categories": ["Apartment"]},
        ) is True

    def test_narrower_categories_uses_current(self):
        from rental_search_agent.client import filter_listings_uses_master

        assert filter_listings_uses_master(
            {"house_categories": ["Apartment"]},
            {"house_categories": ["Apartment", "House"]},
        ) is False


class TestFilterArgsOutsideScrape:
    def test_lower_min_beds_than_scrape_requires_research(self):
        from rental_search_agent.client import filter_args_outside_scrape

        err = filter_args_outside_scrape(
            {"min_bedrooms": 1, "max_bedrooms": 2},
            {"min_bedrooms": 2, "max_bedrooms": 3, "location": "Vancouver, BC"},
        )
        assert err is not None
        assert "rental_search" in err
        assert "min_bedrooms" in err

    def test_restore_max_within_scrape_ok(self):
        from rental_search_agent.client import filter_args_outside_scrape

        assert (
            filter_args_outside_scrape(
                {"max_bedrooms": 3},
                {"min_bedrooms": 2, "max_bedrooms": 3},
            )
            is None
        )

    def test_higher_max_beds_than_scrape_requires_research(self):
        from rental_search_agent.client import filter_args_outside_scrape

        err = filter_args_outside_scrape(
            {"max_bedrooms": 4},
            {"min_bedrooms": 2, "max_bedrooms": 3},
        )
        assert err is not None
        assert "max_bedrooms" in err

    def test_scrape_max_zero_means_unlimited(self):
        from rental_search_agent.client import filter_args_outside_scrape

        assert (
            filter_args_outside_scrape(
                {"max_bedrooms": 5},
                {"min_bedrooms": 2, "max_bedrooms": 0},
            )
            is None
        )


# ---------------------------------------------------------------------------
# Tests: chat agent must not auto-call draft_viewing_plan after calendar slots
# ---------------------------------------------------------------------------

class TestRunAgentStepAutoDraftViewingPlan:
    def test_does_not_auto_draft_viewing_plan_when_llm_forgets(self):
        """After calendar_get_available_slots, if LLM returns no tool calls, chat agent must
        not auto-invoke draft_viewing_plan (booking is out of chat scope)."""
        slots = sample_available_slots(3)
        listing = sample_listing(id="mls-001")
        listing_dict = listing.model_dump()

        from rental_search_agent.agent import build_approval_choices
        choices = build_approval_choices([listing])
        selected_choice = choices[0]

        messages = _base_messages() + [
            {"role": "user", "content": "Find listings"},
            {
                "role": "assistant", "content": "",
                "tool_calls": [{"id": "tc-search", "type": "function", "function": {"name": "rental_search", "arguments": "{}"}}],
            },
            {"role": "tool", "tool_call_id": "tc-search", "content": json.dumps({"listings": [listing_dict], "total_count": 1})},
            {
                "role": "assistant", "content": "",
                "tool_calls": [{"id": "tc-ask", "type": "function", "function": {"name": "ask_user", "arguments": "{}"}}],
            },
            {"role": "tool", "tool_call_id": "tc-ask", "content": json.dumps({"selected": [selected_choice]})},
            {
                "role": "assistant", "content": "",
                "tool_calls": [{"id": "tc-slots", "type": "function", "function": {"name": "calendar_get_available_slots", "arguments": "{}"}}],
            },
            {"role": "tool", "tool_call_id": "tc-slots", "content": json.dumps({"slots": slots})},
        ]

        final = _make_final_reply("I'll help you book viewings.")

        client, model = _make_client(final)
        updated, payload, _ = run_agent_step(client, model, messages)

        assert payload is None
        assert updated[-1]["role"] == "assistant"
        assert updated[-1]["content"] == "I'll help you book viewings."
        # No new draft_viewing_plan tool call after the final LLM reply
        draft_calls = [
            tc
            for m in updated
            if m.get("role") == "assistant"
            for tc in (m.get("tool_calls") or [])
            if (tc.get("function") or {}).get("name") == "draft_viewing_plan"
        ]
        assert draft_calls == []


# ---------------------------------------------------------------------------
# Helpers to build mock streaming OpenAI responses (for run_agent_step_events(stream=True))
# ---------------------------------------------------------------------------

def _make_content_delta_chunk(content: str) -> MagicMock:
    """One streamed chunk carrying a text delta and no tool call info."""
    delta = MagicMock()
    delta.content = content
    delta.tool_calls = None
    choice = MagicMock()
    choice.delta = delta
    chunk = MagicMock()
    chunk.choices = [choice]
    return chunk


def _make_tool_call_delta_chunk(index: int, call_id: str | None = None, name: str | None = None, arguments: str | None = None) -> MagicMock:
    """One streamed chunk carrying a (partial) tool-call delta at the given index."""
    tc_delta = MagicMock()
    tc_delta.index = index
    tc_delta.id = call_id
    if name is not None or arguments is not None:
        fn = MagicMock()
        fn.name = name
        fn.arguments = arguments
        tc_delta.function = fn
    else:
        tc_delta.function = None

    delta = MagicMock()
    delta.content = None
    delta.tool_calls = [tc_delta]
    choice = MagicMock()
    choice.delta = delta
    chunk = MagicMock()
    chunk.choices = [choice]
    return chunk


def _make_streaming_client(*chunk_streams) -> tuple[MagicMock, str]:
    """Build a mock OpenAI client whose chat.completions.create(..., stream=True) returns each
    chunk_streams entry (an iterable of chunks) in sequence."""
    mock_client = MagicMock()
    mock_client.chat.completions.create.side_effect = list(chunk_streams)
    return mock_client, "gpt-4o-mini"


# ---------------------------------------------------------------------------
# Tests: run_agent_step_events(stream=True) — tool status + streamed text events
# ---------------------------------------------------------------------------

class TestRunAgentStepEventsStreaming:
    def test_streams_text_deltas_for_final_reply(self):
        """A plain streamed reply (no tool calls) yields text_delta events in order, then done
        with the fully-assembled content in the final assistant message."""
        stream = [_make_content_delta_chunk("Hello, "), _make_content_delta_chunk("world!")]
        client, model = _make_streaming_client(stream)
        messages = _base_messages() + [{"role": "user", "content": "Hi"}]

        events = list(run_agent_step_events(client, model, messages, stream=True))

        text_deltas = [e["delta"] for e in events if e["type"] == "text_delta"]
        assert text_deltas == ["Hello, ", "world!"]
        done = [e for e in events if e["type"] == "done"][0]
        assert done["messages"][-1]["role"] == "assistant"
        assert done["messages"][-1]["content"] == "Hello, world!"
        assert done["ask_user_payload"] is None

    def test_tool_call_emits_start_and_end_around_execution(self):
        """A streamed tool call (built from partial deltas) yields tool_start before and
        tool_end (ok=True) after the tool runs, with a friendly label and matching seq."""
        rental_search_stream = [
            _make_tool_call_delta_chunk(0, call_id="call-1", name="rental_search", arguments='{"filters": '),
            _make_tool_call_delta_chunk(0, arguments='{"min_bedrooms": 2, "location": "Vancouver"}}'),
        ]
        final_stream = [_make_content_delta_chunk("Found some listings.")]
        sample_resp = RentalSearchResponse(listings=[sample_listing()], total_count=1)

        with patch("rental_search_agent.client.search", return_value=sample_resp):
            client, model = _make_streaming_client(rental_search_stream, final_stream)
            messages = _base_messages() + [{"role": "user", "content": "Find 2 bed in Vancouver"}]
            events = list(run_agent_step_events(client, model, messages, stream=True))

        types = [e["type"] for e in events]
        start_idx = types.index("tool_start")
        end_idx = types.index("tool_end")
        assert start_idx < end_idx
        assert events[start_idx]["name"] == "rental_search"
        assert events[start_idx]["label"] == "Searching for listings..."
        assert events[end_idx]["ok"] is True
        assert events[end_idx]["seq"] == events[start_idx]["seq"]
        # Text from the final (post-tool-call) reply still streams through.
        text_deltas = [e["delta"] for e in events if e["type"] == "text_delta"]
        assert text_deltas == ["Found some listings."]
        done = [e for e in events if e["type"] == "done"][0]
        assert done["messages"][-1]["content"] == "Found some listings."

    def test_ask_user_yields_no_tool_status_and_stops_at_done(self):
        """ask_user has no TOOL_STATUS_LABELS entry, so it never emits tool_start/tool_end; the
        step still ends with a single done event carrying the ask_user_payload."""
        ask_user_stream = [
            _make_tool_call_delta_chunk(
                0,
                call_id="call-ask",
                name="ask_user",
                arguments=json.dumps({"prompt": "Which listing?", "choices": ["A", "B"], "allow_multiple": False}),
            ),
        ]
        client, model = _make_streaming_client(ask_user_stream)
        messages = _base_messages() + [{"role": "user", "content": "Show listings"}]

        events = list(run_agent_step_events(client, model, messages, stream=True))

        assert not any(e["type"] in ("tool_start", "tool_end") for e in events)
        assert [e["type"] for e in events] == ["round_start", "done"]
        done = [e for e in events if e["type"] == "done"][0]
        assert done["ask_user_payload"]["tool_call_id"] == "call-ask"
        assert done["ask_user_payload"]["prompt"] == "Which listing?"

    def test_malformed_tool_call_stream_falls_back_to_non_streaming(self):
        """If the streamed tool-call arguments never parse as valid JSON (simulating a provider
        that streams tool calls inconsistently), the generator falls back to a single
        non-streaming call and still produces a usable result."""
        broken_stream = [
            _make_tool_call_delta_chunk(0, call_id="call-1", name="rental_search", arguments="{not valid json"),
        ]
        fallback_reply = _make_tool_call_reply(
            "rental_search", {"min_bedrooms": 2, "location": "Vancouver"}, call_id="call-2"
        )
        final_stream = [_make_content_delta_chunk("Done.")]
        sample_resp = RentalSearchResponse(listings=[sample_listing()], total_count=1)

        with patch("rental_search_agent.client.search", return_value=sample_resp):
            client, model = _make_streaming_client(broken_stream, fallback_reply, final_stream)
            messages = _base_messages() + [{"role": "user", "content": "Find 2 bed in Vancouver"}]
            events = list(run_agent_step_events(client, model, messages, stream=True))

        done = [e for e in events if e["type"] == "done"][0]
        assert done["ask_user_payload"] is None
        assert done["messages"][-1]["content"] == "Done."

    def test_partial_text_before_malformed_tool_call_is_reset_not_duplicated(self):
        """If the provider streams some assistant text before sending malformed tool-call
        arguments, the fallback must emit a text_reset before its own text_delta, so a consumer
        accumulating text_delta into one string discards the partial text instead of
        concatenating it with the fallback's (full, authoritative) text."""
        broken_stream = [
            _make_content_delta_chunk("Sure, let me "),
            _make_tool_call_delta_chunk(0, call_id="call-1", name="rental_search", arguments="{not valid json"),
        ]
        fallback_reply = _make_tool_call_reply(
            "rental_search", {"min_bedrooms": 2, "location": "Vancouver"}, call_id="call-2"
        )
        final_stream = [_make_content_delta_chunk("Done.")]
        sample_resp = RentalSearchResponse(listings=[sample_listing()], total_count=1)

        with patch("rental_search_agent.client.search", return_value=sample_resp):
            client, model = _make_streaming_client(broken_stream, fallback_reply, final_stream)
            messages = _base_messages() + [{"role": "user", "content": "Find 2 bed in Vancouver"}]
            events = list(run_agent_step_events(client, model, messages, stream=True))

        # The partial "Sure, let me " text_delta arrives, then a text_reset, then no further
        # text_delta until the (unrelated, next-round) final "Done." reply.
        types_and_deltas = [(e["type"], e.get("delta")) for e in events if e["type"] in ("text_delta", "text_reset")]
        assert types_and_deltas[0] == ("text_delta", "Sure, let me ")
        assert types_and_deltas[1] == ("text_reset", None)
        assert types_and_deltas[2] == ("text_delta", "Done.")
        # A consumer that resets its accumulator on text_reset (like the Streamlit UI helper)
        # ends up with just "Done.", not "Sure, let me Done.".
        acc = ""
        for etype, delta in types_and_deltas:
            if etype == "text_reset":
                acc = ""
            else:
                acc += delta
        assert acc == "Done."
