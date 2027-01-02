"""``SearchState`` to and from the JSON that Postgres stores."""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from dataclasses import fields
from typing import Any

from rental_search_agent import client
from rental_search_agent.preference_apply import APPLY_TOOL_NAME
from rental_search_agent.workflows.state import SearchState

_FIELDS = tuple(f.name for f in fields(SearchState))
# How the forms name the tool calls they add to the conversation. Chat's own start with "call".
_FORM_CALLS = ("search-", "apply-")
_RANKING_TOOLS = ("enrich_listings_with_proximity", "score_listings_by_preferences", APPLY_TOOL_NAME)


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
    """Keep only the homes that the assistant can still need.

    Every search, filter and ranking answers with a copy of each home. Those from the forms
    go once a newer one is there. Chat's own calls stay, as they are part of what was said,
    but without their homes. ``client`` reads the same from the result as from ``messages``.
    """
    newest = {kind: call for m in messages for kind, call in _form_calls(m)}
    replaced = {call for m in messages for kind, call in _form_calls(m) if newest[kind] != call}
    messages = _without_calls(messages, replaced)
    needed = _needed_results(messages)
    return [m if i in needed else _without_homes(m) for i, m in enumerate(messages)]


def without_trips(messages: list[dict]) -> list[dict]:
    """Leave out trip times from what tools were given and answered."""
    analyses = {c["id"] for m in messages for c in m.get("tool_calls") or [] if _name(c) == "analyze_listing_preferences"}
    cleaned = []
    for m in messages:
        if m.get("tool_call_id") in analyses:  # its sentences quote them
            m = {**m, "content": json.dumps({"replaced": True})}
        elif m.get("role") == "tool":
            m = {**m, "content": _map_json(m.get("content"), _scrub_trips)}
        elif m.get("tool_calls"):
            m = {**m, "tool_calls": [_scrub_arguments(call) for call in m["tool_calls"]]}
        cleaned.append(m)
    return cleaned


def home_without_trips(home: dict) -> dict:
    home = {**home, "proximity": None}
    if breakdown := home.get("score_breakdown"):
        home["score_breakdown"] = {
            **breakdown,
            "components": {**(breakdown.get("components") or {}), "proximity": None},
            "checklist": [
                {**item, "observed": None, "status": "unknown", "score": None, "source": None, "detail": "Not available"}
                if item.get("group") == "proximity"
                else item
                for item in breakdown.get("checklist") or []
            ],
        }
    return home


def _needed_results(messages: list[dict]) -> set[int]:
    """Which answers hold the homes that ``client`` reads: fetched, ranked and shown."""
    at = {name: client._tool_result_message_index(messages, name) for name in ("rental_search", *_RANKING_TOOLS)}
    ranked = max((at[name] for name in _RANKING_TOOLS if at[name] is not None), default=-1)
    needed = {ranked} if ranked > (-1 if at["rental_search"] is None else at["rental_search"]) else set()
    for i in reversed(range(len(messages))):
        if messages[i].get("role") == "tool" and _homes_in(messages[i]) is not None:
            needed.add(i)
            break
    for i in reversed(range(len(messages))):
        if client._working_searches(messages, i):
            calls = {c["id"] for c in messages[i]["tool_calls"] if _name(c) == "rental_search"}
            needed |= {j for j, m in enumerate(messages) if m.get("tool_call_id") in calls}
            break
    return needed


def _homes_in(message: dict) -> list | None:
    data = _map_json(message.get("content"), lambda value: value, dump=False)
    homes = data.get("listings") if isinstance(data, dict) else None
    return homes if isinstance(homes, list) else None


def _without_homes(message: dict) -> dict:
    if message.get("role") != "tool" or _homes_in(message) is None:
        return message
    data = json.loads(message["content"])
    homes = data.pop("listings")
    return {**message, "content": json.dumps({"total_count": len(homes), **data, "replaced": True})}


def _map_json(text: Any, change: Callable[[Any], Any], dump: bool = True) -> Any:
    """``change`` applied to what some JSON text holds. Text that is not JSON is returned as it is."""
    try:
        value = change(json.loads(text))
    except (TypeError, ValueError):
        return text
    return json.dumps(value) if dump else value


def _scrub_trips(value: Any) -> Any:
    if isinstance(value, list):
        return [_scrub_trips(v) for v in value]
    if not isinstance(value, dict):
        return value
    if isinstance(value.get("proximity"), dict):
        return home_without_trips(value)
    return {k: _scrub_trips(v) for k, v in value.items()}


def _scrub_arguments(call: dict) -> dict:
    function = call.get("function") or {}
    return {**call, "function": {**function, "arguments": _map_json(function.get("arguments"), _scrub_trips)}}


def _name(call: dict) -> str | None:
    return (call.get("function") or {}).get("name")


def _form_calls(message: dict) -> list[tuple[str, str]]:
    ids = [str(call.get("id") or "") for call in message.get("tool_calls") or []]
    return [(kind, call) for call in ids for kind in _FORM_CALLS if call.startswith(kind)]


def _without_calls(messages: list[dict], calls: set[str]) -> list[dict]:
    """Leave out some calls and their answers, and a message that only made those."""
    kept = []
    for m in messages:
        if m.get("tool_call_id") in calls:
            continue
        if any(call in calls for _, call in _form_calls(m)):
            rest = [call for call in m["tool_calls"] if call.get("id") not in calls]
            if not rest and not m.get("content"):
                continue
            m = {k: v for k, v in m.items() if k != "tool_calls"} | ({"tool_calls": rest} if rest else {})
        kept.append(m)
    return kept
