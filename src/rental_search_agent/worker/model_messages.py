"""What the model is sent of a conversation.

The stored one holds every home two or three times, with its whole listing and the working of its
score. A hundred homes would not fit in the model, and each message would pay for them again.
"""

from __future__ import annotations

from typing import Any

from rental_search_agent.db.state_codec import homes_in, map_json, without_homes

# Letters of descriptions in all, shared out evenly. Analysing a home reads the whole listing.
DESCRIPTIONS = 60_000
_FIELDS = (
    "id", "rank", "title", "url", "address", "price", "listing_type", "bedrooms", "bedrooms_display", "bathrooms",
    "sqft", "house_category", "property_category", "ownership_category", "ammenities", "nearby_ammenities",
    "open_house", "stories", "parking_spaces", "parking_type", "lot_size", "listing_age_display",
    "price_change_display", "proximity", "match_score",
)  # fmt: skip


def for_model(messages: list[dict]) -> list[dict]:
    """The same conversation, with only the newest list of homes, and of each home what people ask about."""
    lists = [i for i, m in enumerate(messages) if m.get("role") == "tool" and homes_in(m) is not None]
    newest = lists[-1] if lists else None
    return [_shorter(m) if i == newest else _without_repeats(without_homes(m)) for i, m in enumerate(messages)]


def _shorter(message: dict) -> dict:
    def shorten(result: dict) -> dict:
        homes = result["listings"]
        room = DESCRIPTIONS // max(len(homes), 1)
        return {**result, "listings": [_home(home, room) for home in homes]}

    return {**message, "content": map_json(message["content"], shorten)}


def _home(home: dict[str, Any], room: int) -> dict[str, Any]:
    told = {name: home[name] for name in _FIELDS if home.get(name) not in (None, "")}
    if parts := (home.get("score_breakdown") or {}).get("components"):
        told["score_parts"] = {name: round(score, 2) for name, score in parts.items() if score is not None}
    if text := home.get("description"):
        told["description"] = text if len(text) <= room else text[:room].rstrip() + "…"
    return told


def _without_repeats(message: dict) -> dict:
    """Leave out homes that the model repeated to a tool, which has them already."""
    if not message.get("tool_calls"):
        return message
    return {**message, "tool_calls": [_bare(call) for call in message["tool_calls"]]}


def _bare(call: dict) -> dict:
    def bare(arguments: Any) -> Any:
        return {k: v for k, v in arguments.items() if k != "listings"} if isinstance(arguments, dict) else arguments

    function = call["function"]
    return {**call, "function": {**function, "arguments": map_json(function.get("arguments"), bare)}}
