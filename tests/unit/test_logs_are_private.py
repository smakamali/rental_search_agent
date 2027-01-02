"""Where someone travels to must not be written to a log, however finding it fails."""

import io
import json
import logging
from unittest.mock import patch

import pytest

from rental_search_agent import geocoding
from rental_search_agent.models import ProximityRule
from rental_search_agent.preference_apply import apply_search_preferences
from rental_search_agent.preference_resolution import EffectiveSearchPreferences, stored_prefs_to_effective
from tests.fixtures.app_harness import FakeLLM
from tests.fixtures.sample_data import sample_listings

ADDRESS = "742 Evergreen Terrace"
PREFS = EffectiveSearchPreferences(proximity_preferences=f"30 min drive to {ADDRESS}")
RULES = {"rules": [{"location": ADDRESS, "mode": "drive", "max_minutes": 30}]}


def _logged(caplog) -> str:
    """Everything a handler would write, tracebacks included."""
    formatter = logging.Formatter("%(message)s")
    return "\n".join(formatter.format(record) for record in caplog.records)


@pytest.fixture(autouse=True)
def _keys(monkeypatch):
    monkeypatch.setenv("GOOGLE_MAPS_API_KEY", "test")
    monkeypatch.setattr(geocoding, "_GEOCODE_CACHE", {})


def _apply(caplog, reply, google):
    with (
        caplog.at_level(logging.DEBUG, logger="rental_search_agent"),
        patch("rental_search_agent.proximity_parser.get_llm_client_and_model", return_value=(FakeLLM(reply), "m")),
        patch("urllib.request.urlopen", side_effect=google),
    ):
        result = apply_search_preferences(sample_listings(2), PREFS)
    assert caplog.records
    assert ADDRESS not in _logged(caplog)
    return result


def _answer(body):
    return lambda *_a, **_k: io.BytesIO(json.dumps(body).encode())


@pytest.mark.parametrize(
    "google",
    [
        OSError(f"no route for {ADDRESS}"),
        _answer({"status": "ZERO_RESULTS", "error_message": ADDRESS}),
        _answer({"status": "OK", "results": []}),
        _answer({"status": "OK", "results": [{"formatted_address": ADDRESS}]}),
    ],
)
def test_a_place_that_cannot_be_found(caplog, google):
    _apply(caplog, json.dumps(RULES), google)


@pytest.mark.parametrize(
    "reply",
    [
        RuntimeError(f"Error code: 400 - could not read '{ADDRESS}'"),
        f"not json {ADDRESS}",
        json.dumps({"rules": f"to {ADDRESS}"}),
        json.dumps({"rules": [{"location": ADDRESS, "mode": "broomstick", "max_minutes": "soon"}]}),
        json.dumps([ADDRESS]),
    ],
)
def test_trips_that_cannot_be_read(caplog, reply):
    _apply(caplog, reply, OSError("offline"))


def test_what_streamlit_shows_still_says_what_happened(caplog):
    result = _apply(caplog, RuntimeError("Error code: 400"), OSError("offline"))
    assert result.warnings == ["Failed to parse proximity preferences: Error code: 400"]


def test_a_rule_with_no_place_in_it(caplog):
    with caplog.at_level(logging.DEBUG, logger="rental_search_agent"), patch("urllib.request.urlopen", side_effect=OSError(ADDRESS)):
        geocoding.geocode_proximity_references([ProximityRule(location=ADDRESS, mode="walk", max_minutes=5)])
    assert "Skip" in _logged(caplog) and ADDRESS not in _logged(caplog)


def test_preferences_that_cannot_be_read(caplog):
    with caplog.at_level(logging.DEBUG, logger="rental_search_agent"):
        stored_prefs_to_effective({"budget_max": ADDRESS, "require_den": ADDRESS, "listing_type": ADDRESS, "min_bedrooms": ADDRESS})
    assert "budget_max" in _logged(caplog) and ADDRESS not in _logged(caplog)
