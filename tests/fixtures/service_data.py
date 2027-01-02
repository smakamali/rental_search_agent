"""A scored home and its search, shaped the way the workflows leave them."""

from __future__ import annotations

from rental_search_agent.match_scoring import score_listings_by_preferences
from rental_search_agent.preference_apply import (
    ApplyPreferencesResult,
    make_apply_tool_messages,
    make_rental_search_tool_messages,
    with_display_rank,
)
from rental_search_agent.workflows.state import SearchState
from tests.fixtures.sample_data import sample_listing

RULE = {"location": "Waterfront Station", "mode": "transit", "max_minutes": 40}
TRIP_KEY = "Waterfront Station|transit"
CRITERIA = {
    "listing_type": "for_rent",
    "cities": ["Vancouver, BC"],
    "budget_max": 2900,
    "min_bedrooms": 2,
    "max_bedrooms": None,
    "min_bathrooms": None,
    "min_sqft": None,
    "require_den": False,
    "proximity_preferences": "40 min by transit to Waterfront Station",
    "preferred_directions": [],
    "qualitative_preferences": "",
}
PREFS = {"location": "Vancouver, BC", "listing_type": "for_rent", "budget_max": "2900", "min_bedrooms": "2"}
FILTERS = {"location": "Vancouver, BC", "listing_type": "for_rent", "min_bedrooms": 2, "price_max": 2900}


def raw_homes(n: int = 2) -> list[dict]:
    homes = [
        sample_listing(
            id=f"mls-{i}", address=f"{100 + i} Main St", price=2500 + 100 * i, latitude=49.2, longitude=-123.1,
            listing_type="for_rent", agent_name="An Agent", agent_phone="604-555-0100",
        ).model_dump()
        for i in range(1, n + 1)
    ]
    return with_display_rank(homes)


def ranked_homes(homes: list[dict]) -> list[dict]:
    """Each home is 23 minutes and 7.5 km from work."""
    there = [{**home, "proximity": {TRIP_KEY: {"distance_km": 7.5, "duration_min": 23}}} for home in homes]
    return with_display_rank(score_listings_by_preferences(there, stored_prefs=PREFS, proximity_rules=[RULE]))


def search_messages(homes: list[dict]) -> list[dict]:
    return make_rental_search_tool_messages(FILTERS, {"listings": homes, "total_count": len(homes)})


def ranking_messages(homes: list[dict]) -> list[dict]:
    return make_apply_tool_messages(
        ApplyPreferencesResult(listings=homes, last_sort_by="match_score", display_source="score", applied=True)
    )


def searched_state(n: int = 2) -> SearchState:
    """What is left after a search that found homes and ranked them."""
    raw = raw_homes(n)
    ranked = ranked_homes(raw)
    return SearchState(
        messages=[*search_messages(raw), *ranking_messages(ranked)],
        display_list=ranked,
        master_list=ranked,
        search_master=raw,
        display_source="score",
        last_sort_by="match_score",
        fetched_prefs=PREFS,
    )
