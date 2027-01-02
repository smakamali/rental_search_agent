"""Turns what is stored into what the browser is sent."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from rental_search_agent.analysis_view import highlights_for
from rental_search_agent.api.conversation import conversation, message_text
from rental_search_agent.api.schemas import ActiveRun, Criteria, Home, Region, SearchSummary, SearchView
from rental_search_agent.db.state_codec import state_from_json
from rental_search_agent.listing_display import listing_rank, match_score_display
from rental_search_agent.preference_apply import SCRAPE_PREF_KEYS
from rental_search_agent.preferred_directions import serialize_preferred_directions
from rental_search_agent.search_regions import SEARCH_REGIONS, format_search_locations
from rental_search_agent.workflows.chat_criteria import narrowed_by

if TYPE_CHECKING:
    from sqlalchemy import Row

    from rental_search_agent.db.models import Run, Search

# The criteria behind SCRAPE_PREF_KEYS, in the order of the form.
FETCH_FIELDS = [
    name for name in Criteria.model_fields if (name if name != "cities" else "location") in SCRAPE_PREF_KEYS
]


def no_criteria() -> Criteria:
    empty: dict[str, Any] = dict.fromkeys(Criteria.model_fields)
    empty |= {"listing_type": "for_rent", "cities": [], "require_den": False, "preferred_directions": []}
    empty |= {"proximity_preferences": "", "qualitative_preferences": ""}
    return Criteria(**empty)


def criteria_to_prefs(c: Criteria) -> dict[str, str]:
    """The same text the Streamlit form saves, which is what the workflows read."""
    return {
        "location": format_search_locations(c.cities),
        "listing_type": c.listing_type,
        "budget_max": _number(c.budget_max),
        "min_bedrooms": _number(c.min_bedrooms),
        "max_bedrooms": _number(c.max_bedrooms),
        "min_bathrooms": _number(c.min_bathrooms),
        "require_den": "true" if c.require_den else "",
        "min_sqft": _number(c.min_sqft),
        "proximity_preferences": c.proximity_preferences,
        "preferred_directions": serialize_preferred_directions(c.preferred_directions),
        "qualitative_preferences": c.qualitative_preferences,
    }


def _number(value: float | None) -> str:
    if value is None:
        return ""
    return str(int(value)) if value == int(value) else str(value)


def home_from_listing(listing: dict) -> Home:
    return Home.model_validate(
        {
            **{name: listing.get(name) for name in Home.model_fields},
            "rank": listing_rank(listing, 0),
            "match_pct": match_score_display(listing)[0],
            "listing_type": listing.get("listing_type") or "for_rent",
            "price": listing.get("price") or None,  # the source gives 0 when it does not know
            "highlights": [{"title": h.title, "body": h.body} for h in highlights_for(listing)],
        }
    )


def search_view(
    search: Search,
    active_run: Run | None,
    asked: dict | None,
    unsent: dict | None,
    defaults: tuple[Criteria | None, dict[str, float | None]],
) -> SearchView:
    state = state_from_json(search.state)
    searched = state.fetched_prefs is not None
    return SearchView(
        id=search.id,
        title=search.title,
        saved=search.saved,
        version=search.version,
        criteria=_criteria(search.criteria),
        asked=asked and _criteria(asked),
        fetch_fields=FETCH_FIELDS,
        homes=[home_from_listing(home) for home in state.display_list] if searched else None,
        warnings=search.warnings,
        needs=search.needs,
        can_rerank=bool(state.raw_listings()),
        expired=search.expired,
        active_run=active_run
        and ActiveRun(
            id=active_run.id, action=active_run.kind, message=message_text(active_run.request or {}) or None
        ),
        searched_at=search.fetched_at if searched else None,
        narrowed=narrowed_by(state.messages, state.display_list) if searched else [],
        conversation=conversation(state.messages, search.chat_notes),
        unsent=unsent and unsent.get("text"),
        defaults=defaults[0],
        budgets=defaults[1],
    )


def search_summary(row: Row) -> SearchSummary:
    return SearchSummary(**{**row._mapping, "criteria": _criteria(row.criteria)})


def _criteria(stored: dict | None) -> Criteria:
    return Criteria.model_validate(stored) if stored else no_criteria()


def regions() -> list[Region]:
    return [Region.model_validate(region, from_attributes=True) for region in SEARCH_REGIONS]
