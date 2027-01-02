"""``SearchState`` to and from the JSON that Postgres stores."""

from __future__ import annotations

import math
from dataclasses import fields
from typing import Any

from rental_search_agent.workflows.state import SearchState

_FIELDS = tuple(f.name for f in fields(SearchState))
# How the forms name the tool calls they add to the conversation. Chat's own start with "call".
_FORM_CALLS = ("search-", "apply-")


def state_to_json(state: SearchState) -> dict[str, Any]:
    return {name: clean_json(getattr(state, name)) for name in _FIELDS}


def state_from_json(data: dict[str, Any] | None) -> SearchState:
    return SearchState(**{name: data[name] for name in _FIELDS if name in data}) if data else SearchState()


def clean_json(value: Any) -> Any:
    """A copy without what Postgres refuses: zero bytes, half characters, NaN and infinity."""
    if isinstance(value, str):
        return value.replace("\x00", "").encode("utf-8", "ignore").decode("utf-8")
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {clean_json(k): clean_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean_json(v) for v in value]
    return value


def compact_messages(messages: list[dict]) -> list[dict]:
    """Leave out searches and rankings from the forms that a newer one has replaced.

    Each holds a copy of every home, so without this each new ranking would add another.
    """
    newest = {kind: call for m in messages for kind, call in _form_calls(m)}
    replaced = {call for m in messages for kind, call in _form_calls(m) if newest[kind] != call}
    return _without_calls(messages, replaced)


def without_rankings(messages: list[dict]) -> list[dict]:
    """Leave out every ranking made from the forms. Each holds the trips of every home."""
    return _without_calls(messages, {call for m in messages for kind, call in _form_calls(m) if kind == "apply-"})


def _form_calls(message: dict) -> list[tuple[str, str]]:
    ids = [str(call.get("id") or "") for call in message.get("tool_calls") or []]
    return [(kind, call) for call in ids for kind in _FORM_CALLS if call.startswith(kind)]


def _without_calls(messages: list[dict], calls: set[str]) -> list[dict]:
    """The forms add one call to a message of its own, and its answer."""
    return [
        m
        for m in messages
        if m.get("tool_call_id") not in calls and not any(call in calls for _, call in _form_calls(m))
    ]
