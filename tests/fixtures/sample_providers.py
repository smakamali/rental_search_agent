"""Made-up answers from every paid service: listings, trips, places, travel times, routes, text comparison and the model.

Nothing in here goes online. Two places are special: "Bowen Island, BC" cannot be searched and
"Anmore, BC" has no homes. A trip to Hogwarts cannot be found.
"""

from __future__ import annotations

import math
import re
import time
from contextlib import contextmanager
from unittest.mock import patch

from rental_search_agent.backends.apify_realtor_ca import ApifyRealtorCaBackend
from rental_search_agent.backends.errors import SearchBackendError
from rental_search_agent.models import GeocodedReference, Listing, ProximityRule, RentalSearchResponse
from scripts.build_web_samples import RENT, SALE, _listing
from tests.fixtures.sample_assistant import SampleAssistant, route

WATERFRONT = (49.2858, -123.1115)
_KM_PER_MINUTE = {"walking": 0.08, "transit": 0.35, "driving": 0.5}
_HOMES = {
    f"for_{kind}": [Listing(**{**_listing(kind, i, raw), "proximity": None}) for i, raw in enumerate(homes, 1)]
    for kind, homes in (("rent", RENT), ("sale", SALE))
}


class SampleBackend:
    permissions = ApifyRealtorCaBackend.permissions

    def __init__(self, delay: float = 0) -> None:
        self.delay, self.calls = delay, []

    def search(self, filters) -> RentalSearchResponse:
        self.calls.append(filters)
        time.sleep(self.delay)
        city = filters.location_list()[0].split(",")[0]
        if city == "Bowen Island":
            raise SearchBackendError("Actor run failed: internal detail")
        homes = [
            home
            for home in _HOMES[filters.listing_type]
            if f", {city}," in home.address
            and home.bedrooms >= filters.min_bedrooms
            and (filters.price_max is None or home.price <= filters.price_max)
        ]
        return RentalSearchResponse(listings=homes, total_count=len(homes))


def parse_trips(text: str) -> list[ProximityRule]:
    """Reads "40 min by transit to Waterfront Station", one trip a line or between semicolons."""
    rules = []
    for part in re.split(r"[;\n]", text):
        if found := re.search(r"(\d+)\s*min.*?\b(walk|drive|transit)\b.*?\bto\s+(.+)", part, re.IGNORECASE):
            rules.append(ProximityRule(location=found[3].strip(), mode=found[2].lower(), max_minutes=float(found[1])))
    return rules


def find_places(rules: list[ProximityRule]) -> list[GeocodedReference]:
    lat, lon = WATERFRONT
    return [
        GeocodedReference(location=r.location, lat=lat, lon=lon, display_name=r.location)
        for r in rules
        if "hogwarts" not in r.location.lower()
    ]


def _trip(origin, destination, mode) -> tuple[float, float]:
    north = (origin[0] - destination[0]) * 111.2
    east = (origin[1] - destination[1]) * 111.2 * math.cos(math.radians(origin[0]))
    km = math.hypot(north, east) * 1.3
    return km, km / _KM_PER_MINUTE.get(mode, 0.35)


def embed(texts, model=None) -> list[list[float]]:
    """Texts are alike when they share words."""
    vectors = []
    for text in texts:
        vector = [0.1] * 64
        for word in set(re.findall(r"[a-z]{4,}", text.lower())):
            vector[sum(word.encode()) % 64] += 1.0
        vectors.append(vector)
    return vectors


@contextmanager
def sample_providers(delay: float = 0):
    """Use the made-up answers, in every thread. Gives the listing source, which records its calls."""
    backend = SampleBackend(delay)
    model = (SampleAssistant(pace=min(delay, 0.05)), "sample")
    pkg = "rental_search_agent."
    with (
        patch(pkg + "adapter.get_search_backend", return_value=backend),
        patch(pkg + "preference_apply.parse_proximity_preferences", side_effect=parse_trips),
        patch(pkg + "preference_apply.geocode_proximity_references", side_effect=find_places),
        patch(pkg + "client.do_parse_proximity_preferences", side_effect=parse_trips),
        patch(pkg + "client.do_geocode_proximity_references", side_effect=find_places),
        patch(
            pkg + "proximity._get_distance_matrix_batch",
            side_effect=lambda origins, places, mode: [[_trip(o, p, mode) for p in places] for o in origins],
        ),
        patch(pkg + "proximity.get_nearest_transit_station", side_effect=lambda lat, lon: (lat + 0.003, lon, "Station")),
        patch(
            pkg + "proximity._get_directions",
            side_effect=lambda olat, olon, dlat, dlon, mode: _trip((olat, olon), (dlat, dlon), mode),
        ),
        patch(pkg + "match_scoring.embed_texts", side_effect=embed),
        patch(pkg + "worker.chat.get_llm_client_and_model", return_value=model),
        patch(pkg + "listing_analysis.get_llm_client_and_model", return_value=model),
        patch(pkg + "api.listings.route_to", side_effect=route),
    ):
        yield backend
