"""What happens either side of an assistant turn: messages in, results applied.

The turn itself is ``client.run_agent_step_events``, which already has no UI in it.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import replace
from typing import Any

from rental_search_agent.agent import current_date_context, flow_instructions
from rental_search_agent.preference_resolution import preferences_block
from rental_search_agent.workflows.state import SearchState, fetch_preferences


def build_system_content(prefs: Mapping[str, Any]) -> str:
    """System message: current date, flow instructions, then the current preferences."""
    return current_date_context() + flow_instructions() + "\n\n" + preferences_block(prefs)


def refresh_system_message(messages: list[dict], prefs: Mapping[str, Any]) -> list[dict]:
    """The conversation with its system message rebuilt from the current preferences."""
    return [{"role": "system", "content": build_system_content(prefs)}, *messages[1:]]


def append_user_message(state: SearchState, text: str) -> SearchState:
    """Add what the user typed. Refused while a question waits: its tool call must be
    answered first, or the model provider rejects the conversation."""
    if state.pending_ask is not None:
        raise ValueError("Answer the question first.")
    return replace(state, messages=[*state.messages, {"role": "user", "content": text}])


def answer_question(state: SearchState, answer: str | list[str] | None) -> SearchState:
    """Record the user's answer to the assistant's question and clear the question."""
    pending = state.pending_ask
    if pending is None:
        raise ValueError("There is no question to answer.")
    if pending.get("allow_multiple"):
        content: dict[str, Any] = {
            "selected": answer if isinstance(answer, list) else [answer] if answer else []
        }
    else:
        content = {"answer": answer if isinstance(answer, str) else str(answer or "")}
    message = {
        "role": "tool",
        "tool_call_id": pending["tool_call_id"],
        "content": json.dumps(content),
    }
    return replace(state, messages=[*state.messages, message], pending_ask=None)


def apply_agent_result(
    state: SearchState,
    *,
    messages: list[dict],
    listing_state: dict | None,
    ask_user_payload: dict | None,
    saved_prefs: Mapping[str, Any] | None = None,
) -> SearchState:
    """Apply a finished turn. Results change only if the turn produced a new list.

    ``saved_prefs`` are the preferences as saved after the turn. They are remembered when
    the turn fetched new homes, so that a later form search can tell what has changed.
    """
    state = replace(state, messages=messages)
    if ask_user_payload is not None:
        state = replace(state, pending_ask=ask_user_payload)
    if listing_state is None:
        return state
    if listing_state.get("display_source") is not None:
        state = replace(
            state,
            display_list=listing_state.get("display_list", []),
            display_source=listing_state.get("display_source"),
            last_sort_by=listing_state.get("last_sort_by"),
        )
    if "master_list" in listing_state:
        state = replace(state, master_list=listing_state.get("master_list") or [])
    if "search_master" not in listing_state:
        return replace(state, search_master=state.raw_listings())
    homes = listing_state.get("search_master") or []
    if saved_prefs is not None and homes != state.search_master:
        state = replace(state, fetched_prefs=fetch_preferences(saved_prefs))
    return replace(state, search_master=homes)
