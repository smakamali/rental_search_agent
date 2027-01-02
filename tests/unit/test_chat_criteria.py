"""What a conversation did to a search, read back into the fields of the form."""

import pytest

from rental_search_agent.api.views import no_criteria
from rental_search_agent.workflows.chat_criteria import changes, criteria_after, narrowed_by
from tests.fixtures.conversation import calls, found
from tests.fixtures.service_data import CRITERIA, RULE, raw_homes, searched_state

ERROR = {"error": "No."}
OLD = searched_state(4).messages  # homes at 2600, 2700, 2800 and 2900
HOMES = [{**h, "sqft": 700, "bathrooms": 1.0, "house_category": "Apartment"} for h in raw_homes(4)]
EMPTY = no_criteria().model_dump()
NEW_TRIP = {"location": "UBC", "mode": "transit", "max_minutes": 30}


def _after(*made, homes=HOMES, before=CRITERIA, old=OLD):
    return criteria_after(before, old, [m for one in made for m in calls(one)], homes)


def _changed(after, before=CRITERIA):
    return {k: v for k, v in after.items() if v != before[k]}


def _filter(homes=HOMES, **arguments):
    return ("filter_listings", arguments, found(homes))


def _search(homes=HOMES, **filters):
    return ("rental_search", {"filters": {"min_bedrooms": 2, "location": "Vancouver, BC", **filters}}, found(homes))


def test_a_first_search_fills_in_the_form():
    after = _after(
        _search(location=["Vancouver, BC", "Burnaby, BC"], price_max=3000, max_bedrooms=3, min_bathrooms=1, min_sqft=600),
        before=EMPTY,
        old=[],
    )
    assert _changed(after, EMPTY) == {
        "cities": ["Vancouver, BC", "Burnaby, BC"],
        "budget_max": 3000,
        "min_bedrooms": 2,
        "max_bedrooms": 3,
        "min_bathrooms": 1,
        "min_sqft": 600,
    }


def test_a_new_search_replaces_what_decides_the_fetch_and_keeps_the_rest():
    before = {**CRITERIA, "min_sqft": 500, "qualitative_preferences": "quiet", "require_den": True}
    after = _after(_search(listing_type="for_sale", price_max=800000), before=before)
    assert _changed(after, before) == {"listing_type": "for_sale", "budget_max": 800000, "min_sqft": None}


def test_cities_searched_side_by_side_are_all_kept():
    new = calls(_search(location="Burnaby, BC"), _search(location="Surrey, BC"))
    assert criteria_after(CRITERIA, OLD, new, HOMES)["cities"] == ["Burnaby, BC", "Surrey, BC"]


def test_a_city_named_without_its_province_is_the_same_city():
    assert _changed(_after(_search(location="Vancouver", price_max=2900))) == {}


def test_zero_means_any():
    after = _after(_search(min_bedrooms=0, max_bedrooms=0, price_max=0))
    # The form takes no choice of bedrooms for an unfinished one, and has "any" for 0.
    assert (after["min_bedrooms"], after["max_bedrooms"], after["budget_max"]) == (0, None, None)


def test_a_failed_search_changes_nothing():
    assert _after(("rental_search", {"filters": {"location": "Surrey, BC", "min_bedrooms": 1}}, ERROR)) == CRITERIA


def test_narrowing_changes_the_field_it_names():
    assert _changed(_after(_filter(HOMES[:2], price_max=2700), homes=HOMES[:2])) == {"budget_max": 2700}


def test_narrowing_to_nothing_still_changes_the_field():
    assert _changed(_after(_filter([], price_max=1000), homes=[])) == {"budget_max": 1000}


def test_a_home_that_does_not_say_counts_as_within():
    homes = [{**HOMES[0], "sqft": None}, HOMES[1]]
    assert _changed(_after(_filter(homes, min_sqft=650), homes=homes)) == {"min_sqft": 650}


def test_a_limit_lifted_without_being_named_is_lifted():
    narrowed = {**CRITERIA, "budget_max": 2700}
    old = [*OLD, *calls(_filter(HOMES[:2], price_max=2700))]
    after = _after(_filter(HOMES, proximity_rules=[], sort_by="price"), before=narrowed, old=old)
    assert after["budget_max"] == 2900  # what the homes were searched with


def test_sorting_changes_nothing():
    assert _after(_filter(sort_by="price")) == CRITERIA


def test_talking_changes_nothing():
    assert criteria_after(CRITERIA, OLD, [{"role": "assistant", "content": "Hello."}], HOMES) == CRITERIA


def test_a_new_trip_is_taken_from_the_words_it_was_read_from():
    after = _after(
        ("parse_proximity_preferences", {"proximity_text": "30 min by transit to UBC"}, {"rules": [NEW_TRIP]}),
        ("enrich_listings_with_proximity", {"rules": [NEW_TRIP]}, found(HOMES)),
    )
    assert _changed(after) == {"proximity_preferences": "30 min by transit to UBC"}


def test_a_trip_that_was_never_used_is_not_taken():
    parsed = ("parse_proximity_preferences", {"proximity_text": "30 min to UBC"}, {"rules": [NEW_TRIP]})
    assert _after(parsed) == CRITERIA
    assert _after(parsed, ("enrich_listings_with_proximity", {"rules": [NEW_TRIP]}, ERROR)) == CRITERIA


def test_a_shorter_trip_asked_for_as_a_limit_is_put_into_words():
    shorter = {**RULE, "max_minutes": 25}
    assert _changed(_after(_filter(proximity_rules=[shorter]))) == {
        "proximity_preferences": "25 min by transit to Waterfront Station"
    }


def test_the_same_trip_as_a_limit_changes_nothing():
    old = [*OLD, *calls(("parse_proximity_preferences", {"proximity_text": "x"}, {"rules": [RULE]}))]
    assert _after(_filter(proximity_rules=[{**RULE, "max_minutes": 40.0}]), old=old) == CRITERIA


def test_trips_can_be_dropped():
    assert _changed(_after(_filter(proximity_rules=[]))) == {"proximity_preferences": ""}


def test_ranking_by_words_sets_the_wishes_and_facing():
    after = _after(
        ("score_listings_by_preferences", {"preferences_text": "balcony\n\nProximity: 40 min", "preferred_directions": ["south"]}, found(HOMES))
    )
    assert _changed(after) == {"qualitative_preferences": "balcony", "preferred_directions": ["S"]}


@pytest.mark.parametrize("arguments", [{}, {"preferences_text": "Match my preferences"}, {"preferences_text": ""}])
def test_ranking_without_words_keeps_the_wishes(arguments):
    before = {**CRITERIA, "qualitative_preferences": "quiet"}
    assert _after(("score_listings_by_preferences", arguments, found(HOMES)), before=before) == before


def test_what_the_form_cannot_hold_is_left_as_it_was():
    after = _after(
        _search(price_max=1e12, min_bedrooms=500, min_sqft=400),
        ("score_listings_by_preferences", {"preferences_text": "x" * 501}, found(HOMES)),
    )
    assert _changed(after) == {"min_sqft": 400}


@pytest.mark.parametrize("arguments", ["not json", "[]", '{"filters": "Vancouver"}', '{"filters": {}}'])
def test_arguments_that_make_no_sense_change_nothing(arguments):
    new = calls(_search())
    new[0]["tool_calls"][0]["function"]["arguments"] = arguments
    assert criteria_after(CRITERIA, OLD, new, HOMES)["cities"] == CRITERIA["cities"]


def test_changes_are_said_in_words():
    after = {
        **CRITERIA,
        "cities": ["Vancouver, BC", "Burnaby, BC"],
        "budget_max": 2500,
        "min_bedrooms": 1,
        "max_bedrooms": 2,
        "min_bathrooms": 1.5,
        "min_sqft": 1200,
        "require_den": True,
        "proximity_preferences": "",
        "preferred_directions": ["S", "SW"],
        "qualitative_preferences": "a balcony",
    }
    assert changes(CRITERIA, after) == [
        "Cities: Vancouver, Burnaby",
        "Rent up to $2,500",
        "1 to 2 bedrooms",
        "At least 1.5 bathrooms",
        "At least 1,200 sq ft",
        "Den: needed",
        "Trips: none",
        "Facing: South, South-West",
        "Wishes: a balcony",
    ]
    assert changes(after, {**CRITERIA, "min_bedrooms": None, "budget_max": None})[1:] == [
        "Rent: any",
        "Bedrooms: any",
        "Bathrooms: any",
        "Size: any",
        "Den: not needed",
        "Trips: 40 min by transit to Waterfront Station",
        "Facing: any",
        "Wishes: none",
    ]
    assert changes(CRITERIA, CRITERIA) == []


def test_buying_speaks_of_a_price():
    bought = {**CRITERIA, "listing_type": "for_sale", "budget_max": 800000, "min_bedrooms": 1}
    assert changes(CRITERIA, bought) == ["To buy", "Price up to $800,000", "At least 1 bedroom"]


def test_exactly_so_many_bedrooms():
    assert changes(CRITERIA, {**CRITERIA, "max_bedrooms": 2}) == ["2 bedrooms"]
    assert changes(CRITERIA, {**CRITERIA, "min_bedrooms": None, "max_bedrooms": 1}) == ["At most 1 bedroom"]


TOWNHOUSES = [{**h, "house_category": "Row / Townhouse"} for h in HOMES]


def test_a_form_search_is_not_narrowed():
    assert narrowed_by(OLD, HOMES) == []


def test_narrowed_by_what_the_form_has_no_field_for():
    messages = [*OLD, *calls(_filter(TOWNHOUSES, house_categories=["townhouse"], price_min=1800, price_max=2900))]
    assert narrowed_by(messages, TOWNHOUSES) == ["Townhouses only", "At least $1,800"]
    messages += calls(_filter(TOWNHOUSES, max_bathrooms=1, max_sqft=900))
    assert narrowed_by(messages, TOWNHOUSES) == [
        "Townhouses only",
        "At least $1,800",
        "At most 1 bathroom",
        "At most 900 sq ft",
    ]


def test_several_kinds_of_home():
    messages = [*OLD, *calls(_filter(house_categories=["Apartment", "House", "Duplex", "Loft"]))]
    assert narrowed_by(messages, [{**h, "house_category": "Apartment"} for h in HOMES]) == [
        "Apartments, houses, duplexes or loft only"
    ]


def test_a_search_from_the_chat_can_be_narrower_than_the_form():
    assert narrowed_by(calls(_search(price_min=2000)), HOMES) == ["At least $2,000"]


def test_no_longer_narrowed_once_other_homes_are_back():
    messages = [*OLD, *calls(_filter(TOWNHOUSES, house_categories=["townhouse"]))]
    assert narrowed_by([*messages, *calls(_filter(HOMES, proximity_rules=[]))], HOMES) == []


def test_still_narrowed_after_the_form_ranks_again():
    messages = [*OLD, *calls(_filter(TOWNHOUSES, house_categories=["townhouse"])), *OLD[2:]]
    assert narrowed_by(messages, TOWNHOUSES) == ["Townhouses only"]


def test_a_filter_that_failed_narrowed_nothing():
    assert narrowed_by([*OLD, *calls(("filter_listings", {"price_min": 1000}, ERROR))], HOMES) == []
