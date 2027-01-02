"""What a conversation did to a search, read back into the fields of the form.

The assistant changes a search by calling tools. The form, the ranking and the list of
searches all speak in ``Criteria``, so after each turn its tool calls are turned into those.
"""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping, Sequence
from typing import Any

from pydantic import ValidationError

from rental_search_agent.api.schemas import RequestedCriteria
from rental_search_agent.client import (
    _get_parsed_proximity_rules_from_messages,
    _working_searches,
    get_last_rental_search_filters,
)
from rental_search_agent.filtering import _canonical_house_category, filter_listings
from rental_search_agent.models import RentalSearchFilters
from rental_search_agent.preference_resolution import qualitative_from_preferences_text
from rental_search_agent.preferred_directions import chat_direction_override, display_labels
from rental_search_agent.search_regions import canonicalize_search_locations

# The limits of the form, and what the tools call them.
_LIMITS = {
    "budget_max": "price_max",
    "min_bedrooms": "min_bedrooms",
    "max_bedrooms": "max_bedrooms",
    "min_bathrooms": "min_bathrooms",
    "min_sqft": "min_sqft",
}
# What a home calls the same things.
_FACTS = {"price_max": "price", "price_min": "price", "house_categories": "house_category"}
_KINDS = {
    "apartment": "apartments",
    "house": "houses",
    "row townhouse": "townhouses",
    "duplex": "duplexes",
    "triplex": "triplexes",
    "fourplex": "fourplexes",
    "mobile home": "mobile homes",
}


def criteria_after(before: Mapping[str, Any], old: list[dict], new: list[dict], homes: list[dict]) -> dict[str, Any]:
    """The criteria after a turn. ``old`` and ``new`` are the messages before it and of it,
    and ``homes`` are the ones it left on screen."""
    after = dict(before)
    named: dict[str, Any] = {}  # limits named since the newest search
    searched = changed = False
    trip_words = ""
    rules = _get_parsed_proximity_rules_from_messages(old)
    for i, message in enumerate(new):
        if any(True for _ in _working_searches(new, i)):
            searched, named = True, {}
        for name, arguments, result in _calls(new, i):
            if name == "parse_proximity_preferences":
                trip_words, rules = str(arguments.get("proximity_text") or ""), result.get("rules") or []
            elif name == "enrich_listings_with_proximity":
                if trip_words:
                    fit(after, proximity_preferences=trip_words)
            elif name == "filter_listings":
                changed = True
                named |= {field: arguments[tool] for field, tool in _LIMITS.items() if arguments.get(tool) is not None}
                if "proximity_rules" in arguments:
                    wanted = arguments["proximity_rules"] or []
                    if not wanted:
                        fit(after, proximity_preferences="")
                    elif _same_trips(wanted) != _same_trips(rules):
                        fit(after, proximity_preferences=_in_words(wanted))
                        rules = wanted
            elif name == "score_listings_by_preferences":
                changed = True
                words = str(arguments.get("preferences_text") or "")
                if wishes := qualitative_from_preferences_text(words):
                    fit(after, qualitative_preferences=wishes)
                if facing := chat_direction_override(words, arguments.get("preferred_directions")):
                    fit(after, preferred_directions=facing)
    if searched or changed:
        filters = get_last_rental_search_filters([*old, *new]) or {}
        if searched:
            fit(after, listing_type=filters.get("listing_type") or "for_rent")
            fit(after, cities=_cities(filters, before.get("cities") or []))
        for field, tool in _LIMITS.items():
            # The model can lift a limit without naming it, so only one that every home obeys counts.
            options = ([named[field]] if field in named else []) + ([] if searched else [before.get(field)])
            obeyed = [value for value in options if _all_obey(homes, tool, value)]
            fit(after, **{field: obeyed[0] if obeyed else _limit(field, filters.get(tool))})
    return after


def ranked(messages: list[dict]) -> bool:
    """Whether homes were scored in these messages."""
    return any(name == "score_listings_by_preferences" for i, _ in enumerate(messages) for name, *_ in _calls(messages, i))


def narrowing(messages: list[dict], homes: list[dict]) -> dict[str, Any]:
    """The filters on the homes on screen that the form has no field for."""
    wanted: dict[str, Any] = {}
    for i, _ in enumerate(messages):
        if _working_searches(messages, i):
            wanted = _extras(get_last_rental_search_filters(messages[: _answered(messages, i)]) or {})
        for name, arguments, _result in _calls(messages, i):
            if name == "filter_listings":
                wanted = {**wanted, **_extras(arguments)}
    # The model can lift one without naming it, so only those that every home obeys count.
    return {key: value for key, value in wanted.items() if _all_obey(homes, key, value)}


def narrowed_by(messages: list[dict], homes: list[dict]) -> list[str]:
    """The same, in words."""
    limits = narrowing(messages, homes)
    lines = {
        "house_categories": lambda kinds: _only(kinds),
        "price_min": lambda value: f"At least {_money(value)}",
        "max_bathrooms": lambda value: f"At most {_count(value, 'bathroom')}",
        "max_sqft": lambda value: f"At most {value:,.0f} sq ft",
    }
    return [say(limits[key]) for key, say in lines.items() if key in limits]


def changes(before: Mapping[str, Any], after: Mapping[str, Any]) -> list[str]:
    """What is different, in the words of the form."""
    differs = {key for key in after if after[key] != before.get(key)}
    buying = after["listing_type"] == "for_sale"
    lines = []
    if "listing_type" in differs:
        lines.append("To buy" if buying else "To rent")
    if "cities" in differs:
        lines.append("Cities: " + (", ".join(city.split(",")[0] for city in after["cities"]) or "none"))
    if "budget_max" in differs:
        what, value = "Price" if buying else "Rent", after["budget_max"]
        lines.append(f"{what}: any" if value is None else f"{what} up to {_money(value)}")
    if differs & {"min_bedrooms", "max_bedrooms"}:
        lines.append(_bedrooms(after["min_bedrooms"], after["max_bedrooms"]))
    if "min_bathrooms" in differs:
        value = after["min_bathrooms"]
        lines.append("Bathrooms: any" if value is None else f"At least {_count(value, 'bathroom')}")
    if "min_sqft" in differs:
        value = after["min_sqft"]
        lines.append("Size: any" if value is None else f"At least {value:,.0f} sq ft")
    if "require_den" in differs:
        lines.append("Den: needed" if after["require_den"] else "Den: not needed")
    if "proximity_preferences" in differs:
        lines.append("Trips: " + (after["proximity_preferences"] or "none"))
    if "preferred_directions" in differs:
        lines.append("Facing: " + (", ".join(display_labels(after["preferred_directions"])) or "any"))
    if "qualitative_preferences" in differs:
        lines.append("Wishes: " + (after["qualitative_preferences"] or "none"))
    return lines


# --- Reading the conversation ---------------------------------------------


def _calls(messages: list[dict], index: int) -> Iterator[tuple[str, dict, dict]]:
    """Name, arguments and result of each tool call in one message that worked."""
    results = {m.get("tool_call_id"): m.get("content") for m in messages[index + 1 : _answered(messages, index)]}
    for call in messages[index].get("tool_calls") or []:
        function = call.get("function") or {}
        result = _object(results.get(call.get("id")))
        if result and "error" not in result:
            yield function.get("name") or "", _object(function.get("arguments")), result


def _answered(messages: list[dict], index: int) -> int:
    """Where the answers to the calls of one message end."""
    end = index + 1
    while end < len(messages) and messages[end].get("role") == "tool":
        end += 1
    return end


def _object(text: Any) -> dict:
    try:
        value = json.loads(text or "{}")
    except (TypeError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


# --- Fitting it to the form -----------------------------------------------


def fit(criteria: dict[str, Any], **change: Any) -> None:
    """Change one field, unless the form could not hold the value."""
    try:
        fitted = RequestedCriteria.model_validate({**criteria, **change})
    except ValidationError:
        return
    criteria.update({field: getattr(fitted, field) for field in change})


def _cities(filters: Mapping[str, Any], before: Sequence[str]) -> list[str]:
    """The searched cities, spelled as they were if they were there already."""
    try:
        cities = RentalSearchFilters.model_validate({"min_bedrooms": 0, "location": filters.get("location")})
    except ValidationError:
        return list(before)
    known = {city.split(",")[0].strip().lower(): city for city in before}
    searched = canonicalize_search_locations(cities.location_list())
    return [known.get(city.lower(), city) for city in searched]


def _limit(field: str, value: Any) -> float | None:
    """A limit of the search. Zero is how the source says there is none, and how the form does for bedrooms."""
    return value if _number(value) or (field == "min_bedrooms" and _number(value) == 0) else None


def _number(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _all_obey(homes: list[dict], limit: str, value: Any) -> bool:
    """Whether every home is within a limit. One that does not say is not counted against it."""
    if value is None:
        return False
    fact = _FACTS.get(limit, limit.partition("_")[2])
    stated = [home for home in homes if home.get(fact) is not None]
    try:
        return filter_listings(stated, {limit: value}).total_count == len(stated)
    except ValidationError:
        return False


def _same_trips(rules: list[Any]) -> set[tuple]:
    return {(str(r.get("location")).lower(), r.get("mode"), _number(r.get("max_minutes"))) for r in rules if isinstance(r, dict)}


def _in_words(rules: list[Any]) -> str:
    means = {"walk": "on foot", "drive": "by car", "transit": "by transit"}
    return "; ".join(
        f"{_number(r.get('max_minutes')) or 0:g} min {means.get(r.get('mode'), '')} to {r.get('location')}"
        for r in rules
        if isinstance(r, dict)
    )


# --- Saying it ------------------------------------------------------------


def _extras(filters: Mapping[str, Any]) -> dict[str, Any]:
    """The filters the form has no field for."""
    numbers = {key: _number(filters.get(key)) for key in ("price_min", "max_bathrooms", "max_sqft")}
    kinds = [str(kind) for kind in filters.get("house_categories") or [] if str(kind or "").strip()]
    return {key: value for key, value in numbers.items() if value} | ({"house_categories": kinds} if kinds else {})


def _only(kinds: list[str]) -> str:
    names = list(dict.fromkeys(_KINDS.get(_canonical_house_category(kind), kind.lower()) for kind in kinds))
    joined = " or ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)
    return f"{joined[:1].upper()}{joined[1:]} only"


def _bedrooms(least: int | None, most: int | None) -> str:
    if not least and most is None:
        return "Bedrooms: any"
    if not least:
        return f"At most {_count(most, 'bedroom')}"
    if most is None:
        return f"At least {_count(least, 'bedroom')}"
    return _count(least, "bedroom") if least == most else f"{least} to {_count(most, 'bedroom')}"


def _count(value: float, thing: str) -> str:
    return f"{value:g} {thing}" + ("" if value == 1 else "s")


def _money(value: float) -> str:
    return f"${value:,.0f}"
