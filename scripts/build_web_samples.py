"""Write the made-up homes the web app shows until it is connected to real searches.

The homes are invented. Their scores and criteria are not: they come from the same code that
scores real listings, so the screens are built against the data they will really get. Nothing
here goes online.

Run from the repository root: python scripts/build_web_samples.py
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rental_search_agent import match_scoring, search_regions  # noqa: E402
from rental_search_agent.listing_display import listing_result_identity  # noqa: E402
from rental_search_agent.models import Listing, ProximityRule  # noqa: E402
from rental_search_agent.preference_apply import with_display_rank  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "web" / "src" / "sample"
WORK = "Waterfront Station|transit"
RULE = ProximityRule(location="Waterfront Station", mode="transit", max_minutes=40)
WISHES = "balcony, pets allowed, parking, quiet and bright"

CRITERIA = {
    "cities": ["Vancouver, BC", "Burnaby, BC"],
    "min_bedrooms": 2,
    "max_bedrooms": None,
    "min_bathrooms": None,
    "min_sqft": 750,
    "require_den": False,
    "proximity_preferences": "40 min by transit to Waterfront Station",
    "preferred_directions": ["W"],
    "qualitative_preferences": WISHES,
}
DAWSON = (49.2650, -123.0030)


def _home(street, city, price, at, trip, sqft, wishes, text, **more) -> dict:
    """``trip`` is minutes to work. ``wishes`` stands in for the text comparison, 0 to 1."""
    return {
        "address": f"{street}, {city}, British Columbia",
        "price": price,
        "latitude": at and at[0],
        "longitude": at and at[1],
        "proximity": {WORK: trip and {"distance_km": round(trip * 0.34, 1), "duration_min": trip}},
        "sqft": sqft,
        "description": text,
        "wishes": wishes,
        "bedrooms": 2,
        "bathrooms": 1,
        "house_category": "Apartment",
        "listing_age_hours": 72,
        **more,
    }


RENT = [
    _home("Victoria Dr at E 14th", "Vancouver", 2650, (49.2578, -123.0655), 19, 815, 0.84, "Corner suite on the second floor with a deep west-facing balcony, a gas range and a full-size washer and dryer. Pets allowed. One parking stall.", parking_spaces=1, listing_age_hours=40),
    _home("Vanness Ave at Joyce", "Vancouver", 2580, (49.2402, -123.0365), 23, 790, 0.72, "Split two-bedroom plan on the eleventh floor with a balcony. Pets allowed. Parking and a storage locker are included.", parking_spaces=1, bathrooms=2, listing_age_hours=20),
    _home("E 10th at Main", "Vancouver", 2895, (49.2612, -123.1000), 21, 760, 0.90, "Top-floor character suite with original fir floors, a small balcony and morning light. East-facing. Cats OK.", listing_age_hours=120),
    _home("Dawson St at Willingdon", "Burnaby", 2790, DAWSON, 31, 842, 0.80, "Newer concrete building with a gym and a wide, west-facing balcony looking toward the city. Underground parking.", parking_spaces=1, parking_type="Underground", bathrooms=2),
    _home("Dawson St at Willingdon, high floor", "Burnaby", 2890, DAWSON, 31, 905, 0.78, "The same building on the twenty-first floor. North-facing, with a balcony and a flex room for a desk.", parking_spaces=1, bathrooms=2, bedrooms_display="2 + 1", has_den=True),
    _home("Dawson St at Willingdon, garden level", "Burnaby", 2450, DAWSON, 31, 768, 0.48, "Ground-floor suite with a south-facing patio. Parking is not available with this home.", parking_spaces=0),
    _home("Beresford St at Willingdon", "Burnaby", 2500, (49.2262, -123.0060), 28, 805, 0.66, "Bright south-facing suite across from the park, with a balcony. Heat and hot water are included. Pets allowed.", listing_age_hours=150),
    _home("W 4th at Balsam", "Vancouver", 3050, (49.2680, -123.1610), 29, 720, 0.82, "Main floor of a house, six blocks from the beach, with a shared back garden. West-facing. Dogs OK.", house_category="House", listing_age_hours=96),
    _home("Laneway off E Pender", "Vancouver", 2400, (49.2797, -123.0450), 28, None, 0.60, "Detached laneway house with its own entrance and a small fenced patio. Pet-friendly.", house_category="House", listing_age_hours=190),
    _home("Cambie St at W 39th", "Vancouver", 2850, (49.2352, -123.1185), 20, 870, 0.76, "Quiet garden-side suite with air conditioning and a large covered balcony, west-facing. The building does not allow pets.", parking_spaces=1, bathrooms=2, listing_age_hours=44),
    _home("Royal Oak Ave at Imperial", "Burnaby", 2350, (49.2185, -122.9905), 44, 830, 0.44, "Older, well-kept building with large rooms, an east-facing balcony and shared laundry on each floor.", listing_age_hours=290),
    _home("Near Commercial Drive", "Vancouver", 2700, None, None, 780, None, None, listing_age_hours=None, bathrooms=None),
]
SALE = [
    _home("Woodland Dr at E 8th", "Vancouver", 879000, (49.2630, -123.0715), 20, 842, 0.86, "Corner two-bedroom in a small building, with a west-facing balcony and a new roof. Pets allowed.", parking_spaces=1),
    _home("Sussex Ave at Kingsway", "Burnaby", 815000, (49.2290, -123.0010), 28, 880, 0.70, "Renovated suite with a wide, west-facing balcony, one parking stall and a storage locker.", parking_spaces=1, listing_age_hours=120),
    _home("Lougheed Hwy at Madison", "Burnaby", 799000, (49.2668, -123.0090), 31, 820, 0.68, "High-floor home in a newer concrete tower, with a balcony and views toward the city. Pets allowed.", parking_spaces=2, listing_age_hours=22),
    _home("Quebec St at E 12th", "Vancouver", 949000, (49.2590, -123.1025), 21, 795, 0.88, "Top-floor suite with original floors, tall windows and a small balcony. East-facing. Cats OK.", listing_age_hours=210),
    _home("Ash St at W 41st", "Vancouver", 1049000, (49.2335, -123.1200), 20, 905, 0.74, "Garden-level home with air conditioning and a covered balcony, west-facing.", parking_spaces=1, listing_age_hours=150, bedrooms_display="2 + 1", has_den=True),
    _home("Triumph St at Nanaimo", "Vancouver", 725000, (49.2850, -123.0530), 28, 690, 0.58, "Compact two-bedroom close to the port, sold with one parking stall. Pet-friendly.", parking_spaces=1, listing_age_hours=330),
    _home("Imperial St at MacPherson", "Burnaby", 689000, (49.2220, -122.9950), 44, 865, 0.46, "Well-kept older suite with large rooms, a balcony and a shared garden.", listing_age_hours=500),
    _home("Half duplex off Fraser St", "Vancouver", 1250000, (49.2440, -123.0905), 33, 1380, 0.80, "Half duplex with a west-facing deck, a garage and a fenced garden. Pets allowed.", bedrooms=3, bathrooms=2.5, parking_spaces=2, house_category="Duplex", ownership_category="Freehold", lot_size="33 x 122 ft", listing_age_hours=60),
    _home("Hastings St at Gilmore", "Burnaby", 768000, (49.2812, -123.0140), 52, 812, 0.52, "Second-floor suite above the shops, with a balcony facing south.", parking_spaces=0, listing_age_hours=240),
    _home("Near Burnaby Lake", "Burnaby", 835000, (49.2480, -122.9600), None, 798, None, None, listing_age_hours=None),
]


def _listing(kind: str, index: int, raw: dict) -> dict:
    listing_type = {"rent": "for_rent", "sale": "for_sale"}[kind]
    facts = {k: v for k, v in raw.items() if k != "wishes"}
    if kind == "sale":
        facts.setdefault("ownership_category", "Condominium/Strata")
    listing = Listing(
        id=f"sample-{kind}-{index}",
        title=raw["address"].split(",")[0],
        url="https://www.realtor.ca/",
        source="Sample",
        brokerage_name="Sample Brokerage",
        listing_type=listing_type,
        **facts,
    )
    return listing.model_dump()


def _scored(kind: str, homes: list[dict], budget: int) -> list[dict]:
    listings = [_listing(kind, i, raw) for i, raw in enumerate(homes, 1)]
    wishes = [raw["wishes"] for raw in homes]
    compared = [item for item, wish in zip(listings, wishes) if wish is not None]
    plain = [item for item, wish in zip(listings, wishes) if wish is None]
    likeness = [wish for wish in wishes if wish is not None]

    def embed(texts, model=None):
        """Vectors whose closeness to the wishes is the number given for each home."""
        if len(texts) == 1:
            return [[1.0, 0.0]]
        return [[w, math.sqrt(1 - w * w)] for w in likeness]

    with mock.patch.object(match_scoring, "embed_texts", embed):
        scored = match_scoring.score_listings_by_preferences(
            compared,
            stored_prefs={
                "budget_max": str(budget),
                "min_bedrooms": str(CRITERIA["min_bedrooms"]),
                "min_sqft": str(CRITERIA["min_sqft"]),
                "preferred_directions": "W",
                "qualitative_preferences": WISHES,
            },
            proximity_rules=[RULE.model_dump()],
        )
    ranked = with_display_rank(scored + plain)
    return [{**h, "match_pct": listing_result_identity(h, i)["match_pct"]} for i, h in enumerate(ranked)]


def _regions() -> list[dict]:
    regions = [r for r in vars(search_regions).values() if isinstance(r, search_regions.SearchRegion)]
    return [
        {"name": r.name, "cities": [{"label": c.label, "search_location": c.search_location} for c in r.cities]}
        for r in regions
    ]


def build(out: Path) -> None:
    budgets = {"rent": 2900, "sale": 1_000_000}
    files = {
        "rent": _scored("rent", RENT, budgets["rent"]),
        "sale": _scored("sale", SALE, budgets["sale"]),
        "criteria": {
            kind: {"listing_type": f"for_{kind}", "budget_max": budget, **CRITERIA} for kind, budget in budgets.items()
        },
        "regions": _regions(),
    }
    out.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        text = json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True)
        (out / f"{name}.json").write_text(text + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    build(OUT)
