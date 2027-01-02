"""Compare one listing with what the user wants.

Permission (``CapabilityPolicy.can_analyze``) and caching belong to the caller.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from rental_search_agent.client import (
    _get_active_search_criteria_from_messages,
    _get_parsed_proximity_rules_from_messages,
)
from rental_search_agent.listing_analysis import analyze_listing_against_preferences
from rental_search_agent.preference_resolution import (
    EffectiveSearchPreferences,
    is_placeholder_qualitative,
    merge_chat_over_stored,
    stored_prefs_to_effective,
)
from rental_search_agent.preferred_directions import (
    format_facing_suffix,
    parse_preferred_directions,
)

logger = logging.getLogger(__name__)

# Used when the only preferences are structured ones such as budget.
DEFAULT_PREFERENCES_TEXT = "Match my search preferences"


@dataclass(frozen=True)
class AnalysisInputs:
    preferences_text: str
    stored_prefs: dict
    chat_criteria: dict
    proximity_rules: list[dict]
    effective_prefs: EffectiveSearchPreferences


def prepare_analysis(prefs: Mapping[str, Any], messages: list[dict]) -> AnalysisInputs | None:
    """Gather what to compare a listing with, or None when no preference could affect it."""
    qualitative = (prefs.get("qualitative_preferences") or "").strip()
    text = _preferences_text(prefs, qualitative)
    if not text:
        if not stored_prefs_to_effective(prefs).has_score_relevant_prefs():
            return None
        text = DEFAULT_PREFERENCES_TEXT

    chat = dict(_get_active_search_criteria_from_messages(messages) or {})
    if qualitative and not is_placeholder_qualitative(qualitative):
        chat["qualitative_preferences"] = qualitative
    effective = merge_chat_over_stored(prefs, chat)
    if is_placeholder_qualitative(effective.qualitative_preferences):
        effective = effective.model_copy(update={"qualitative_preferences": ""})
    return AnalysisInputs(
        preferences_text=text,
        stored_prefs=dict(prefs),
        chat_criteria=chat,
        proximity_rules=_get_parsed_proximity_rules_from_messages(messages) or [],
        effective_prefs=effective,
    )


def run_analysis(listing: dict, inputs: AnalysisInputs, *, conversation_context: str = "") -> dict:
    """Analyze one listing. Returns ``{"error": str}`` on failure instead of raising."""
    try:
        return analyze_listing_against_preferences(
            listing,
            inputs.preferences_text,
            conversation_context=conversation_context or None,
            stored_prefs=inputs.stored_prefs,
            chat_criteria=inputs.chat_criteria,
            proximity_rules=inputs.proximity_rules,
            effective_prefs=inputs.effective_prefs,
        )
    except Exception as e:
        logger.warning(
            "Listing analysis failed listing_id=%s: %s", listing.get("id"), e, exc_info=True
        )
        return {"error": str(e)}


def _preferences_text(prefs: Mapping[str, Any], qualitative: str) -> str:
    proximity = (prefs.get("proximity_preferences") or "").strip()
    facing = format_facing_suffix(parse_preferred_directions(prefs.get("preferred_directions")))
    parts = [qualitative, f"Proximity: {proximity}" if proximity else "", facing]
    return "\n\n".join(part for part in parts if part)
