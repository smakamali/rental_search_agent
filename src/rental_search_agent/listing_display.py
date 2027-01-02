"""Facts about one listing, formatted for display. Shared by every UI, so no UI library here."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Literal

from rental_search_agent.display_format import (
    format_count,
    format_currency,
    format_duration,
    format_percentage,
    format_sqft,
    get_score_color,
    proximity_criterion_name,
    score_to_pct,
    split_listing_address,
)
from rental_search_agent.geocoding import NEAREST_TRANSIT_LOCATION

_SORT_BY_LABELS = {
    "semantic_score": "Match",
    "match_score": "Match",
    "proximity": "Proximity",
    "price": "Price",
    "listing_age_hours": "Newest",
    "bedrooms": "Bedrooms",
    "bathrooms": "Bathrooms",
    "sqft": "Size",
    "address": "Address",
}
_TRANSIT_LOCATION_ALIASES = frozenset(
    {
        NEAREST_TRANSIT_LOCATION,
        "nearest transit",
        "transit",
    }
)
_MODE_WORDS = {
    "walk": "walk",
    "walking": "walk",
    "drive": "drive",
    "driving": "drive",
    "transit": "transit",
}
_UNAVAILABLE_TOKENS = frozenset({"none", "nan", "null", "n/a", "nat"})


def _is_finite_number(value: Any) -> bool:
    try:
        n = float(value)
    except (TypeError, ValueError):
        return False
    return math.isfinite(n)


def _finite_or_none(value: Any) -> float | None:
    if value is None or value == "":
        return None
    if not _is_finite_number(value):
        return None
    return float(value)


def _plain_display_text(value: Any, fallback: str = "—") -> str:
    """Coerce scraped values for UI. Never returns None/NaN/null tokens."""
    if value is None or isinstance(value, bool):
        return fallback
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if not math.isfinite(float(value)):
            return fallback
        text = str(int(value)) if float(value) == int(value) else str(value)
    else:
        text = str(value).strip()
    if not text or text.lower() in _UNAVAILABLE_TOKENS:
        return fallback
    return text


def ordered_by_caption(sort_by: str | None) -> str | None:
    """Passive ordering hint from last_sort_by. None when the mapping is unknown."""
    label = format_sort_by_label(sort_by)
    if not label:
        return None
    return f"Ordered by {label.lower()}"


def format_map_coverage(total: int, mapped: int) -> str:
    """User-facing count of plotted vs unmappable listings."""
    skipped = max(0, int(total) - int(mapped))
    if skipped == 0:
        if mapped == 1:
            return "1 result on map"
        return f"{mapped} results on map"
    skipped_txt = (
        "1 listing has no mappable location"
        if skipped == 1
        else f"{skipped} listings have no mappable location"
    )
    return f"{mapped} of {total} results on map · {skipped_txt}"


def format_sort_by_label(sort_by: str | None) -> str | None:
    """Display-only label for last_sort_by. Does not change sort behavior."""
    if not sort_by:
        return None
    return _SORT_BY_LABELS.get(str(sort_by).strip())


def listing_match_score(listing_or_score: Any) -> float | None:
    """Overall Match: match_score preferred, semantic_score fallback."""
    if listing_or_score is None:
        return None
    if isinstance(listing_or_score, dict):
        score = listing_or_score.get("match_score")
        if score is None:
            score = listing_or_score.get("semantic_score")
        return _finite_or_none(score)
    return _finite_or_none(listing_or_score)


def match_score_display(listing_or_score: Any) -> tuple[int | None, str]:
    """Return (percent, get_score_color hex) for compact Match visualization."""
    score = listing_match_score(listing_or_score)
    pct = score_to_pct(score) if score is not None else None
    color = get_score_color(pct) if pct is not None else "#888888"
    return pct, color


def _format_match_score(listing: dict) -> str:
    """Match score display: overall match_score (fallback semantic_score) as %, or '—'."""
    pct, _color = match_score_display(listing)
    if pct is None:
        return "—"
    return format_percentage(pct)


def listing_address_parts(listing: dict) -> tuple[str, str]:
    """Street / locality using split_listing_address. Empty address stays '—'."""
    address = listing.get("address") if isinstance(listing, dict) else None
    postal = listing.get("postal_code") if isinstance(listing, dict) else None
    address_text = _plain_display_text(address, fallback="")
    postal_text = _plain_display_text(postal, fallback="")
    if not address_text:
        return ("—", postal_text)
    return split_listing_address(address_text, postal_text or None)


def listing_rank(listing: dict, fallback_index: int) -> Any:
    """Authoritative listing['rank']; position is only a missing-field fallback."""
    rank = listing.get("rank") if isinstance(listing, dict) else None
    if rank is None or rank == "":
        return fallback_index + 1
    if _is_finite_number(rank):
        n = float(rank)
        return int(n) if n == int(n) else n
    return fallback_index + 1


def listing_result_identity(listing: dict, fallback_index: int) -> dict[str, Any]:
    """Canonical rank/Match shared by Grid, Table, and Map for one listing."""
    pct, color = match_score_display(listing)
    return {
        "id": listing.get("id") if isinstance(listing, dict) else None,
        "rank": listing_rank(listing, fallback_index),
        "match_pct": pct,
        "match_color": color,
    }


@dataclass(frozen=True)
class ProximityDisplayItem:
    location: str
    mode: str
    status: Literal["available", "unavailable"]
    duration_min: float | None
    distance_km: float | None
    display_text: str
    unavailable_text: str | None


def _is_nearest_transit(location: str) -> bool:
    loc = (location or "").strip().lower()
    return loc in _TRANSIT_LOCATION_ALIASES or loc.startswith("nearest transit")


def _split_proximity_key(rule_key: Any) -> tuple[str, str]:
    raw = str(rule_key or "").strip()
    if "|" in raw:
        location, mode = raw.split("|", 1)
        return location.strip(), mode.strip().lower()
    return raw, ""


def _available_proximity_text(
    location: str,
    mode: str,
    duration_min: float | None,
    distance_km: float | None,
) -> str:
    transit = _is_nearest_transit(location)
    mode_word = _MODE_WORDS.get(mode, mode)
    if duration_min is not None:
        dur = format_duration(duration_min)
        if transit:
            if mode_word:
                return f"{dur} {mode_word} to transit"
            return f"{dur} to transit"
        return f"{dur} to {location}"
    if distance_km is not None:
        dist = f"{float(distance_km):.1f} km"
        if transit:
            if mode_word:
                return f"{dist} {mode_word} to transit"
            return f"{dist} to transit"
        return f"{dist} to {location}"
    return ""


def parse_proximity_display(proximity: dict | None) -> list[ProximityDisplayItem]:
    """Structured proximity rows for every results view. Never emits '(some unknown)'."""
    if not proximity or not isinstance(proximity, dict):
        return []
    items: list[ProximityDisplayItem] = []
    for rule_key, val in proximity.items():
        location, mode = _split_proximity_key(rule_key)
        if not location:
            location = "location"
        criterion = proximity_criterion_name(mode or None, location)
        unavailable_text = f"{criterion} unavailable"
        duration_min = None
        distance_km = None
        if isinstance(val, dict):
            duration_min = _finite_or_none(val.get("duration_min"))
            distance_km = _finite_or_none(val.get("distance_km"))
        if duration_min is None and distance_km is None:
            items.append(
                ProximityDisplayItem(
                    location=location,
                    mode=mode,
                    status="unavailable",
                    duration_min=None,
                    distance_km=None,
                    display_text=unavailable_text,
                    unavailable_text=unavailable_text,
                )
            )
            continue
        items.append(
            ProximityDisplayItem(
                location=location,
                mode=mode,
                status="available",
                duration_min=duration_min,
                distance_km=distance_km,
                display_text=_available_proximity_text(
                    location, mode, duration_min, distance_km
                ),
                unavailable_text=None,
            )
        )
    return items


def proximity_unavailable_summary(items: list[ProximityDisplayItem]) -> str | None:
    n = sum(1 for item in items if item.status == "unavailable")
    if n == 0:
        return None
    if n == 1:
        return "1 proximity criterion unavailable"
    return f"{n} proximity criteria unavailable"


def format_proximity_caption(items: list[ProximityDisplayItem]) -> str:
    """Compact joined caption for current Grid/Table. No '(some unknown)'."""
    if not items:
        return "—"
    parts: list[str] = []
    unavailable_texts: list[str] = []
    for item in items:
        if item.status == "available":
            if item.display_text:
                parts.append(item.display_text)
        else:
            unavailable_texts.append(item.unavailable_text or item.display_text)
    if len(unavailable_texts) == 1:
        parts.append(unavailable_texts[0])
    elif len(unavailable_texts) > 1:
        summary = proximity_unavailable_summary(items)
        if summary:
            parts.append(summary)
    return "; ".join(parts) if parts else "—"


def _format_proximity_display(proximity: dict | None) -> str:
    """Compatibility wrapper: structured proximity joined into one caption."""
    return format_proximity_caption(parse_proximity_display(proximity))


def listing_tag_labels(listing: dict) -> list[str]:
    """Freshness/open-house/price-drop labels; empty when none apply."""
    badges: list[str] = []
    age_hours = listing.get("listing_age_hours")
    if age_hours is not None:
        try:
            if float(age_hours) <= 48:
                badges.append("New")
        except (TypeError, ValueError):
            pass
    if listing.get("open_house"):
        badges.append("Open house")
    if listing.get("price_change_display"):
        badges.append("Reduced")
    return badges


def _format_tags(listing: dict) -> str:
    """Joined tags using the same labels as Grid; empty string when none apply."""
    return " · ".join(listing_tag_labels(listing))


def _format_days_on_market(listing: dict) -> str:
    """'Days on Market', approximated from listing_age_hours (parsed from the actor's
    relative freshness text, e.g. '18 hours ago') — the actor has no exact DOM field."""
    hours = _finite_or_none(listing.get("listing_age_hours"))
    if hours is None:
        return "—"
    return f"{round(hours / 24)}d"


def _format_bedrooms(listing: dict) -> str:
    """Bedroom count for display, preserving the source's den notation (e.g. '2 + 1')."""
    display = _plain_display_text(listing.get("bedrooms_display"), fallback="")
    if display:
        return display
    bedrooms = listing.get("bedrooms")
    if bedrooms is None or bedrooms == "":
        return "—"
    if _is_finite_number(bedrooms):
        n = float(bedrooms)
        if n == int(n):
            return str(int(n))
        return f"{n:g}"
    return _plain_display_text(bedrooms)


def format_property_basics(listing: dict) -> str:
    """Compact facts for Grid: '3 bd · 2 ba · 1,852 sq ft'. Omits missing segments."""
    parts: list[str] = []
    beds = _format_bedrooms(listing)
    if beds != "—":
        parts.append(f"{beds} bd")
    baths = format_count(listing.get("bathrooms"))
    if baths != "—":
        parts.append(f"{baths} ba")
    size = format_sqft(listing.get("sqft"))
    if size != "—":
        parts.append(size)
    return " · ".join(parts)


def proximity_card_lines(items: list[ProximityDisplayItem]) -> list[tuple[str, str]]:
    """One display line per proximity criterion for Grid. Never '(some unknown)'."""
    lines: list[tuple[str, str]] = []
    for item in items:
        if item.status == "available":
            if item.display_text:
                lines.append(("available", item.display_text))
            continue
        text = item.unavailable_text or item.display_text
        if text:
            lines.append(("unavailable", f"ⓘ {text}"))
    return lines


def _format_listing_price(listing: dict) -> str:
    """Human-readable price for Grid/Table.

    Prefer the numeric ``price`` field so scraped ``price_display`` cannot inject
    Markdown links into any Markdown render path. Fall back to plain display text.
    """
    price = listing.get("price")
    if price is not None:
        formatted = format_currency(price)
        if formatted != "—":
            return formatted
    return _plain_display_text(listing.get("price_display"))


def _format_map_price_label(listing: dict) -> str:
    """Compact currency for map pins: $2,800, or $1.25M when price >= 1e6."""
    price = listing.get("price")
    if price is None:
        return "—"
    try:
        value = float(price)
    except (TypeError, ValueError):
        return "—"
    if not math.isfinite(value):
        return "—"
    if value >= 1_000_000:
        millions = value / 1_000_000
        formatted = f"{millions:.2f}".rstrip("0").rstrip(".")
        return f"${formatted}M"
    return f"${int(round(value)):,}"
