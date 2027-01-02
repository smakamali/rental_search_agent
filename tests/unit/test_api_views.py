"""What the browser is sent, and how its criteria become the preferences Python reads."""

import json
from pathlib import Path

import pytest

from rental_search_agent.api.schemas import Criteria, Home
from rental_search_agent.api.views import criteria_to_prefs, home_from_listing, regions
from rental_search_agent.listing_display import match_score_display
from rental_search_agent.preference_resolution import SEARCH_PREF_KEYS, stored_prefs_to_effective
from scripts.export_openapi import OUT, build
from tests.fixtures.service_data import CRITERIA, TRIP_KEY, ranked_homes, raw_homes

LISTING = ranked_homes(raw_homes(1))[0]


def test_a_ranked_home():
    home = home_from_listing(LISTING)
    assert (home.rank, home.price, home.listing_type) == (1, 2600, "for_rent")
    assert home.proximity[TRIP_KEY].duration_min == 23
    assert home.score_breakdown.components.proximity is not None
    assert {item.id for item in home.score_breakdown.checklist} >= {"budget", "beds", f"proximity:{TRIP_KEY}"}


def test_a_home_not_ranked_yet():
    home = home_from_listing(raw_homes(1)[0])
    assert (home.match_pct, home.score_breakdown, home.proximity) == (None, None, None)


def test_a_trip_that_is_not_known():
    assert home_from_listing({**LISTING, "proximity": {TRIP_KEY: None}}).proximity == {TRIP_KEY: None}


def test_an_unknown_price_is_not_zero():
    assert home_from_listing({**LISTING, "price": 0}).price is None


def test_agent_details_are_not_sent():
    assert "agent_phone" not in Home.model_fields
    assert "604-555-0100" not in home_from_listing(LISTING).model_dump_json()


@pytest.mark.parametrize("score", [0.125, 0.845, 0.005, 1.0, None])
def test_match_is_rounded_as_everywhere_else(score):
    listing = {**LISTING, "match_score": score}
    assert home_from_listing(listing).match_pct == match_score_display(listing)[0]


def test_criteria_become_the_same_text_the_form_saves():
    prefs = criteria_to_prefs(
        Criteria(
            **{
                **CRITERIA,
                "cities": ["Vancouver, BC", "Burnaby, BC"],
                "require_den": True,
                "min_bathrooms": 1.5,
                "preferred_directions": ["W", "N"],
            }
        )
    )
    assert set(prefs) == set(SEARCH_PREF_KEYS)
    assert prefs["location"] == "Burnaby, BC; Vancouver, BC"
    assert (prefs["budget_max"], prefs["min_bedrooms"], prefs["max_bedrooms"]) == ("2900", "2", "")
    assert (prefs["min_bathrooms"], prefs["require_den"], prefs["preferred_directions"]) == ("1.5", "true", "N,W")


def test_large_amounts_keep_every_digit():
    prefs = criteria_to_prefs(Criteria(**{**CRITERIA, "budget_max": 1234567, "min_bedrooms": 0, "require_den": False}))
    assert (prefs["budget_max"], prefs["min_bedrooms"], prefs["require_den"]) == ("1234567", "0", "")
    assert stored_prefs_to_effective(prefs).budget_max == 1234567


def test_regions_are_the_ones_in_the_samples():
    sample = Path(__file__).parents[2] / "web" / "src" / "sample" / "regions.json"
    assert [region.model_dump() for region in regions()] == json.loads(sample.read_text("utf-8"))


def test_the_description_of_the_service_is_up_to_date():
    saved = OUT.read_text("utf-8") if OUT.exists() else ""
    assert saved == build(), "Run python scripts/export_openapi.py"
