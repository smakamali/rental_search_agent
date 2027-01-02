"""Plain warnings for people, in place of what the providers said."""

from __future__ import annotations

import json

from rental_search_agent.client import _working_searches
from rental_search_agent.geocoding import NEAREST_TRANSIT_LOCATION
from rental_search_agent.workflows.state import SearchState

UNRANKED = "These homes are not ranked yet. Choose Update ranking."
NO_TRIPS = "We could not work out trip times, so they were not used in this ranking."
NO_SCORES = "We could not score these homes, so they are in the order the source gave them."
NO_COMPARISON = "We could not compare these homes with your own words, so they were not used in this ranking."
OTHER = "Part of this search did not work, so some of what you asked for may be missing."


def people_warnings(state: SearchState, wishes: str = "") -> list[str]:
    """What someone should know about these homes, each thing once. ``wishes`` is what they asked for in words."""
    steps = [_plain(warning) for warning in state.warnings]
    # Scoring leaves the comparison out when it fails, and says so only in the log.
    homes = state.display_list
    if wishes.strip() and homes and NO_SCORES not in steps and all(h.get("semantic_score") is None for h in homes):
        steps.append(NO_COMPARISON)
    return list(dict.fromkeys([*missed_cities(state), *steps, *_places_not_found(state)]))


def step_failed(warnings: list[str]) -> bool:
    """Whether ranking again may do better, without any change to the search."""
    return any(w in (NO_TRIPS, NO_SCORES, NO_COMPARISON, OTHER) for w in warnings)


def _plain(warning: str) -> str:
    # The steps that say which they are. Everything else comes from the trips step,
    # which passes on whatever its provider said.
    if warning.startswith(("Could not score", "Preference scoring")):
        return NO_SCORES
    if warning.startswith("Could not apply"):
        return OTHER
    return NO_TRIPS


def missed_cities(state: SearchState) -> list[str]:
    payload = _newest_search(state.messages)
    missed = [_city(f.get("location")) for f in payload["failed_locations"]]
    if not missed:
        return []
    shown = [_city(place) for place in payload["searched_locations"]]
    rest = f"the other {len(shown)} cities" if len(shown) > 3 else f"{_join(shown)} only"
    return [f"{_join(missed)} could not be searched. Showing {rest}."]


def _newest_search(messages: list[dict]) -> dict[str, list]:
    """Which cities the last search reached. The assistant may have made several calls for it."""
    both: dict[str, list] = {"searched_locations": [], "failed_locations": []}
    for i in reversed(range(len(messages))):
        if _working_searches(messages, i):
            calls = {c["id"] for c in messages[i]["tool_calls"] if c["function"]["name"] == "rental_search"}
            for answer in (json.loads(m.get("content") or "{}") for m in messages if m.get("tool_call_id") in calls):
                for name, places in both.items():
                    places += answer.get(name) or []
            break
    return both


def _city(place: str | None) -> str:
    return str(place or "").split(",")[0].strip()


def _join(names: list[str]) -> str:
    return " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)


def _places_not_found(state: SearchState) -> list[str]:
    """Places that no home could be measured to, which usually means the place was not found."""
    on_map = [h for h in state.display_list if h.get("latitude") is not None and h.get("longitude") is not None]
    trips = [(key, trip) for home in on_map for key, trip in (home.get("proximity") or {}).items()]
    reached = {key for key, trip in trips if trip and trip.get("duration_min") is not None}
    missing = dict.fromkeys(key.rpartition("|")[0] for key, _ in trips if key not in reached)
    return [
        "We could not work out trips to the nearest transit station."
        if place.lower() == NEAREST_TRANSIT_LOCATION
        else f"We could not work out trips to {place}. Check the spelling or add the city."
        for place in missing
    ]
