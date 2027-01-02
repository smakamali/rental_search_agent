"""One trip from a home, part by part, asked from Google when someone wants to see it.

Nothing is kept: Google's terms allow showing a route, not storing it.
"""

from __future__ import annotations

import json
import logging
import urllib.parse
import urllib.request
from itertools import groupby
from typing import Any

from rental_search_agent.geocoding import NEAREST_TRANSIT_LOCATION, _get_api_key, geocode_location
from rental_search_agent.logging_config import describe_error
from rental_search_agent.proximity import _normalize_mode, get_nearest_transit_station

logger = logging.getLogger(__name__)

TIMEOUT = 5
_MODES = {"WALKING": "walk", "DRIVING": "drive", "TRANSIT": "transit"}


def route_to(lat: float, lon: float, place: str, mode: str) -> dict[str, Any] | None:
    """Leaving now: ``{"minutes", "parts"}``, or None when there is no route to show."""
    try:
        there = _find(lat, lon, place)
        leg = there and _directions((lat, lon), there, _normalize_mode(mode))
        return leg and _parts(leg)
    except Exception as error:  # the message can hold the address and the key
        logger.warning("No route: %s", describe_error(error))
        return None


def _find(lat: float, lon: float, place: str) -> tuple[float, float] | None:
    if place.strip().lower() == NEAREST_TRANSIT_LOCATION:
        station = get_nearest_transit_station(lat, lon)
        return station and station[:2]
    found = geocode_location(place)
    return found.lat, found.lon


def _directions(start: tuple[float, float], end: tuple[float, float], mode: str) -> dict[str, Any] | None:
    points = {name: f"{lat},{lon}" for name, (lat, lon) in (("origin", start), ("destination", end))}
    query = urllib.parse.urlencode({**points, "mode": mode, "key": _get_api_key()})
    with urllib.request.urlopen(f"https://maps.googleapis.com/maps/api/directions/json?{query}", timeout=TIMEOUT) as r:
        answer = json.loads(r.read())
    if answer.get("status") != "OK":
        logger.warning("No route: Directions API status=%s", answer.get("status"))
        return None
    return answer["routes"][0]["legs"][0]


def _parts(leg: dict[str, Any]) -> dict[str, Any]:
    """Walking is one part, each ride another. What is left of the time is spent waiting."""
    parts, seconds = [], []
    for _, steps in groupby(enumerate(leg["steps"]), key=lambda s: s[0] if s[1].get("transit_details") else s[1]["travel_mode"]):
        steps = [step for _, step in steps]
        ride = steps[0].get("transit_details") or {}
        parts.append(
            {
                "mode": _MODES.get(steps[0]["travel_mode"], "walk"),
                "line": _line(ride["line"]) if ride.get("line") else None,
                "from_stop": (ride.get("departure_stop") or {}).get("name"),
                "to_stop": (ride.get("arrival_stop") or {}).get("name"),
                "path": [step["polyline"]["points"] for step in steps],
            }
        )
        seconds.append(sum(step["duration"]["value"] for step in steps))
    waiting = leg["duration"]["value"] - sum(seconds)
    if waiting >= 60:
        parts.append({"mode": "wait", "line": None, "from_stop": None, "to_stop": None, "path": []})
        seconds.append(waiting)
    # Rounded on the clock, not one by one, so that the parts add up to the whole.
    passed = [round(sum(seconds[:i]) / 60) for i in range(len(seconds) + 1)]
    for part, before, after in zip(parts, passed, passed[1:]):
        part["minutes"] = after - before
    return {"minutes": passed[-1], "parts": parts}


def _line(line: dict[str, Any]) -> str:
    """"Expo Line", or "Bus 99" for lines that go by a number."""
    short = line.get("short_name")
    if not short:
        return line.get("name") or "transit"
    return f"{(line.get('vehicle') or {}).get('name') or ''} {short}".strip()
