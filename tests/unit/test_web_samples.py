"""The web app's sample homes have the shape and wording of real scored listings."""

import json
from pathlib import Path

import pytest

from rental_search_agent.api.schemas import Home
from rental_search_agent.models import Listing
from scripts.build_web_samples import build

ROOT = Path(__file__).parents[2] / "web" / "src" / "sample"
FILES = ("rent", "sale", "criteria", "regions")


def _load(name):
    return json.loads((ROOT / f"{name}.json").read_text("utf-8"))


@pytest.mark.parametrize("name, kind, count", [("rent", "for_rent", 12), ("sale", "for_sale", 10)])
def test_samples_have_the_real_shape(name, kind, count):
    homes = _load(name)
    assert len(homes) == count
    for i, home in enumerate(homes):
        assert set(home) == set(Listing.model_fields) | {"rank", "match_pct", "highlights"}
        Listing.model_validate(home)
        Home.model_validate(home)
        assert home["listing_type"] == kind and home["rank"] == i + 1
        assert home["brokerage_name"] == "Sample Brokerage" and home["agent_name"] is None


def test_samples_cover_the_awkward_cases():
    rent, sale = _load("rent"), _load("sale")
    homes = rent + sale
    statuses = {c["status"] for h in homes if h["score_breakdown"] for c in h["score_breakdown"]["checklist"]}
    assert statuses == {"met", "partial", "unmet", "unknown"}
    assert any(h["latitude"] is None for h in homes)
    assert any(h["match_pct"] is None for h in homes)
    assert any(h["sqft"] is None for h in homes)
    assert any(h["bedrooms_display"] for h in homes)
    assert any(h["lot_size"] for h in sale)
    spots = [(h["latitude"], h["longitude"]) for h in rent if h["latitude"]]
    assert len(spots) == 11
    assert len(set(spots)) == len(spots) - 2  # three rentals share one building


def test_samples_are_up_to_date(tmp_path):
    build(tmp_path)
    for name in FILES:
        assert json.loads((tmp_path / f"{name}.json").read_text("utf-8")) == _load(name), name
