"""Which homes to show, and in what order."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from rental_search_agent.filtering import filter_listings
from rental_search_agent.listing_display import listing_match_score
from rental_search_agent.models import ProximityRule
from rental_search_agent.proximity_parser import parse_proximity_preferences
from rental_search_agent.workflows.state import SearchState

logger = logging.getLogger(__name__)

# The commute text and the rules it parsed to. Parsing calls a model, so callers keep this.
ParsedRules = tuple[str, list[ProximityRule]]

UNPARSED_COMMUTE_WARNING = (
    "Could not parse proximity preferences; showing results unfiltered."
)


@dataclass(frozen=True)
class DisplayListings:
    listings: list[dict]
    parsed_rules: ParsedRules | None
    warning: str | None = None


def listings_for_display(
    state: SearchState,
    proximity_text: str,
    *,
    parsed_rules: ParsedRules | None = None,
) -> DisplayListings:
    """Apply the commute limit and the default order to the current results.

    Keep the returned ``parsed_rules`` and pass them back next time.
    """
    listings = state.display_list
    warning = None
    # This must NOT re-sort listings itself (e.g. "closest first"): the agent already
    # asks for sort_by="proximity", so its order and each listing's 'rank' (used for
    # "listing N" references) agree. A separate sort here would reorder rows without
    # renumbering them.
    if proximity_text and state.display_source == "enrich" and listings:
        parsed_rules, warning = _rules_for(proximity_text, parsed_rules)
        if warning is None and parsed_rules and parsed_rules[1]:
            listings = _within_commute_limits(listings, parsed_rules[1])
    # Best matches first, but only when no explicit other sort is active. Otherwise this
    # would undo e.g. a price sort the agent just told the user about.
    if state.last_sort_by in (None, "semantic_score", "match_score"):
        listings = sort_by_match_score(listings)
    return DisplayListings(listings=listings, parsed_rules=parsed_rules, warning=warning)


def sort_by_match_score(listings: list[dict]) -> list[dict]:
    """Display-only: sort by match_score (fallback semantic_score) desc when available.

    Each listing's 'rank' is unchanged: the order shown changes, but 'rank' still
    identifies listings for "listing N" references.
    """
    if not any(listing_match_score(item) is not None for item in listings):
        return listings

    def _key(item: dict) -> tuple:
        score = listing_match_score(item)
        if score is None:
            return (1, -1.0)
        return (0, -score)

    return sorted(listings, key=_key)


def _rules_for(
    proximity_text: str, parsed: ParsedRules | None
) -> tuple[ParsedRules | None, str | None]:
    """Reuse rules already parsed from this text, else parse it. Returns (rules, warning)."""
    if parsed is not None and parsed[0] == proximity_text and parsed[1]:
        return parsed, None
    try:
        return (proximity_text, parse_proximity_preferences(proximity_text)), None
    except Exception:
        logger.warning("Proximity preference parse failed", exc_info=True)
        return parsed, UNPARSED_COMMUTE_WARNING


def _within_commute_limits(listings: list[dict], rules: list[ProximityRule]) -> list[dict]:
    """Keep homes within every rule, or all of them if filtering itself fails."""
    # filter_listings validates through the Listing model, which drops 'rank'. Put it back
    # by id so the UI keeps the same numbers the agent uses.
    rank_by_id = {
        lst.get("id"): lst.get("rank")
        for lst in listings
        if isinstance(lst, dict) and lst.get("id") is not None
    }
    try:
        resp = filter_listings(listings, {}, proximity_rules=rules)
        result = [lst.model_dump() if hasattr(lst, "model_dump") else lst for lst in resp.listings]
    except Exception:
        logger.warning("Proximity filter safeguard failed; showing unfiltered", exc_info=True)
        return listings
    for lst in result:
        if isinstance(lst, dict) and lst.get("id") in rank_by_id:
            lst["rank"] = rank_by_id[lst["id"]]
    return result
