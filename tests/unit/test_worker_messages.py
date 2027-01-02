"""Warnings are written for people. What went wrong inside stays in the log."""

import pytest

from rental_search_agent.preference_apply import make_rental_search_tool_messages
from rental_search_agent.worker.messages import people_warnings
from rental_search_agent.workflows.state import SearchState

NO_TRIPS = "We could not work out trip times, so they were not used in this ranking."
NO_SCORES = "We could not score these homes, so they are in the order the source gave them."
OTHER = "Part of this search did not work, so some of what you asked for may be missing."


def _home(**trips):
    return {"latitude": 49.2, "longitude": -123.1, "proximity": {k.replace("_", "|"): v for k, v in trips.items()}}


KNOWN = {"distance_km": 5, "duration_min": 20}


def _searched(searched, failed):
    payload = {
        "listings": [],
        "searched_locations": searched,
        "failed_locations": [{"location": city, "error": "sk-abc"} for city in failed],
    }
    return make_rental_search_tool_messages({"location": searched + failed}, payload)


def test_nothing_wrong():
    assert people_warnings(SearchState()) == []


@pytest.mark.parametrize(
    "warning, shown",
    [
        ("Failed to parse proximity preferences: Error code: 401 - sk-abc", NO_TRIPS),
        ("GOOGLE_MAPS_API_KEY is not set.", NO_TRIPS),
        ("No proximity rules could be parsed from preferences.", NO_TRIPS),
        ("Could not score listings: sk-abc", NO_SCORES),
        ("Could not apply structural filters: sk-abc", OTHER),
    ],
)
def test_provider_errors_are_not_shown_to_people(warning, shown):
    assert people_warnings(SearchState(warnings=[warning])) == [shown]


def test_the_same_thing_is_said_once():
    state = SearchState(warnings=["Could not compute proximity: a", "Could not compute proximity: b"])
    assert people_warnings(state) == [NO_TRIPS]


def test_a_place_that_cannot_be_found_is_named():
    state = SearchState(display_list=[_home(Hogwarts_transit=None, Work_drive=KNOWN), _home(Hogwarts_transit=None, Work_drive=None)])
    assert people_warnings(state) == ["We could not work out trips to Hogwarts. Check the spelling or add the city."]


def test_a_place_some_homes_can_reach_is_fine():
    assert people_warnings(SearchState(display_list=[_home(Work_drive=KNOWN), _home(Work_drive=None)])) == []


def test_homes_without_a_position_say_nothing_about_the_place():
    home = {**_home(Work_drive=None), "latitude": None}
    assert people_warnings(SearchState(display_list=[home])) == []


def test_one_place_two_ways_is_named_once_and_stations_have_no_spelling():
    homes = [_home(Hogwarts_transit=None, Hogwarts_drive=None, **{"nearest transit station_walk": None})]
    assert people_warnings(SearchState(display_list=homes)) == [
        "We could not work out trips to Hogwarts. Check the spelling or add the city.",
        "We could not work out trips to the nearest transit station.",
    ]


@pytest.mark.parametrize(
    "searched, failed, shown",
    [
        (["Vancouver, BC"], ["Burnaby, BC"], "Burnaby could not be searched. Showing Vancouver only."),
        (
            ["Vancouver, BC", "Surrey, BC"],
            ["Burnaby, BC", "Delta, BC", "Langley, BC"],
            "Burnaby, Delta and Langley could not be searched. Showing Vancouver and Surrey only.",
        ),
        (
            ["A, BC", "B, BC", "C, BC", "D, BC"],
            ["Burnaby, BC"],
            "Burnaby could not be searched. Showing the other 4 cities.",
        ),
    ],
)
def test_missed_cities_are_named(searched, failed, shown):
    assert people_warnings(SearchState(messages=_searched(searched, failed))) == [shown]


def test_only_the_newest_search_counts():
    messages = [*_searched(["Vancouver, BC"], ["Burnaby, BC"]), *_searched(["Vancouver, BC"], [])]
    assert people_warnings(SearchState(messages=messages)) == []
