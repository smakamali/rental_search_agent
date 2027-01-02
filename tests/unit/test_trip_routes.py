"""One trip as Google describes it, turned into parts and lines for the map."""

import io
import json
import logging
import urllib.error
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import pytest

from rental_search_agent import trip_routes
from rental_search_agent.geocoding import NEAREST_TRANSIT_LOCATION
from rental_search_agent.models import GeocodedReference

WORK = GeocodedReference(location="Work", lat=49.28, lon=-123.11, display_name="Work")


def _step(mode, seconds, path, **transit):
    step = {"travel_mode": mode, "duration": {"value": seconds}, "polyline": {"points": path}}
    return step | ({"transit_details": transit} if transit else {})


def _ride(seconds, path, line, start="Commercial", end="Waterfront"):
    return _step("TRANSIT", seconds, path, line=line, departure_stop={"name": start}, arrival_stop={"name": end})


EXPO = {"name": "Expo Line", "vehicle": {"name": "Subway"}}
BUS = {"name": "Commercial-Broadway / UBC", "short_name": "99", "vehicle": {"name": "Bus"}}


@pytest.fixture
def google(monkeypatch):
    """Answers the next request, and keeps its address."""
    monkeypatch.setenv("GOOGLE_MAPS_API_KEY", "secret-key")
    asked = []

    def answer(steps=(), seconds=None, status="OK", error=None):
        leg = {"duration": {"value": seconds or sum(s["duration"]["value"] for s in steps)}, "steps": list(steps)}
        body = {"status": status, "routes": [{"legs": [leg]}] if steps else []}

        def open_(url, timeout):
            asked.append((parse_qs(urlparse(url).query), timeout))
            if error:
                raise error
            return io.BytesIO(json.dumps(body).encode())

        patch("rental_search_agent.trip_routes.urllib.request.urlopen", open_).start()
        patch("rental_search_agent.trip_routes.geocode_location", return_value=WORK).start()
        return asked

    yield answer
    patch.stopall()


def _route(mode="transit", place="Work"):
    return trip_routes.route_to(49.25, -123.07, place, mode)


def test_walking_is_merged_and_rides_are_named(google):
    asked = google([_step("WALKING", 100, "a"), _step("WALKING", 200, "b"), _ride(840, "c", EXPO), _step("WALKING", 180, "d")])
    assert _route() == {
        "minutes": 22,
        "parts": [
            {"mode": "walk", "minutes": 5, "line": None, "from_stop": None, "to_stop": None, "path": ["a", "b"]},
            {"mode": "transit", "minutes": 14, "line": "Expo Line", "from_stop": "Commercial", "to_stop": "Waterfront", "path": ["c"]},
            {"mode": "walk", "minutes": 3, "line": None, "from_stop": None, "to_stop": None, "path": ["d"]},
        ],
    }
    query, timeout = asked[0]
    assert (query["origin"], query["destination"], query["mode"]) == (["49.25,-123.07"], ["49.28,-123.11"], ["transit"])
    assert timeout == 5


def test_waiting_between_rides_is_a_part_and_the_minutes_add_up(google):
    google([_step("WALKING", 130, "a"), _ride(310, "b", BUS), _ride(290, "c", EXPO)], seconds=1000)
    route = _route()
    assert [(p["mode"], p["line"]) for p in route["parts"]] == [
        ("walk", None), ("transit", "Bus 99"), ("transit", "Expo Line"), ("wait", None),
    ]
    assert sum(p["minutes"] for p in route["parts"]) == route["minutes"] == 17


def test_driving_is_one_part(google):
    asked = google([_step("DRIVING", 300, "a"), _step("DRIVING", 400, "b")])
    assert [(p["mode"], p["minutes"], p["path"]) for p in _route("drive")["parts"]] == [("drive", 12, ["a", "b"])]
    assert asked[0][0]["mode"] == ["driving"]


def test_the_nearest_station_is_looked_up_for_this_home(google):
    asked = google([_step("WALKING", 60, "a")])
    with patch("rental_search_agent.trip_routes.get_nearest_transit_station", return_value=(49.26, -123.06, "Nanaimo")) as near:
        assert _route("walk", NEAREST_TRANSIT_LOCATION)["minutes"] == 1
    near.assert_called_once_with(49.25, -123.07)
    assert asked[0][0]["destination"] == ["49.26,-123.06"]


def test_no_route(google):
    google(status="ZERO_RESULTS")
    assert _route() is None


def test_a_failure_gives_nothing_and_logs_no_address_or_key(google, caplog):
    caplog.set_level(logging.DEBUG)
    google(error=urllib.error.URLError("https://maps?key=secret-key&destination=Work"))
    assert _route() is None
    google(status="REQUEST_DENIED")
    assert _route() is None
    assert caplog.text and "secret-key" not in caplog.text and "Work" not in caplog.text


def test_a_place_that_cannot_be_found(google):
    google([_step("WALKING", 60, "a")])
    with patch("rental_search_agent.trip_routes.geocode_location", side_effect=ValueError("no")):
        assert _route() is None
    with patch("rental_search_agent.trip_routes.get_nearest_transit_station", return_value=None):
        assert _route("walk", NEAREST_TRANSIT_LOCATION) is None
