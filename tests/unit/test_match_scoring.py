"""Unit tests for multi-metric match scoring combine + component formulas."""

from unittest.mock import patch

from rental_search_agent.match_scoring import (
    combine_component_scores,
    score_listings_by_preferences,
)
from rental_search_agent.models import Listing
from rental_search_agent.preference_criteria import (
    AMENITY_FEATURES,
    build_structural_checklist,
    extract_amenity_features,
    match_amenity_feature,
    score_amenity,
    score_proximity,
    score_structural,
)
from rental_search_agent.preference_resolution import EffectiveSearchPreferences
from rental_search_agent.scoring_config import DEFAULT_WEIGHTS, get_score_weights


def _listing(**kwargs) -> dict:
    base = {
        "id": "1",
        "title": "Test",
        "url": "https://example.com/1",
        "address": "123 Main St",
        "price": 2500.0,
        "bedrooms": 2,
        "bathrooms": 1.0,
        "sqft": 800.0,
        "description": "Bright unit with balcony and parking included.",
        "ammenities": "Balcony, Gym",
        "parking_spaces": 1,
        "has_den": False,
    }
    base.update(kwargs)
    return base


class TestCombine:
    def test_excludes_none_and_renormalizes(self):
        weights = {"structural": 0.5, "proximity": 0.5, "amenity": 0.5, "semantic": 0.5}
        result = combine_component_scores(
            {"structural": 1.0, "proximity": 0.0, "amenity": None, "semantic": None},
            weights,
        )
        assert result == 0.5

    def test_coverage_not_in_overall(self):
        weights = {"structural": 1.0, "proximity": 0, "amenity": 0, "semantic": 0}
        result = combine_component_scores(
            {"coverage": 0.0, "structural": 1.0, "proximity": None, "amenity": None, "semantic": None},
            weights,
        )
        assert result == 1.0

    def test_all_missing_returns_none(self):
        assert (
            combine_component_scores(
                {k: None for k in ("structural", "proximity", "amenity", "semantic")}
            )
            is None
        )


class TestStructuralAndProximity:
    def test_structural_budget_and_beds(self):
        prefs = EffectiveSearchPreferences(budget_max=3000, min_bedrooms=2)
        listing = _listing(price=2500, bedrooms=2)
        score = score_structural(prefs, listing)
        assert score is not None
        assert score >= 0.99

    def test_structural_over_budget_decays(self):
        prefs = EffectiveSearchPreferences(budget_max=2000)
        listing = _listing(price=2500)
        score = score_structural(prefs, listing)
        assert score is not None
        assert 0.0 <= score < 1.0

    def test_proximity_graded(self):
        listing = _listing(
            proximity={"downtown|drive": {"duration_min": 15, "distance_km": 5}}
        )
        rules = [{"location": "downtown", "mode": "drive", "max_minutes": 30}]
        score = score_proximity(listing, rules)
        assert score == 1.0  # under cap = full credit

    def test_proximity_at_limit_is_full_credit(self):
        listing = _listing(
            proximity={"downtown|drive": {"duration_min": 30, "distance_km": 10}}
        )
        rules = [{"location": "downtown", "mode": "drive", "max_minutes": 30}]
        assert score_proximity(listing, rules) == 1.0

    def test_proximity_over_limit_decays(self):
        listing = _listing(
            proximity={"downtown|drive": {"duration_min": 37.5, "distance_km": 12}}
        )
        rules = [{"location": "downtown", "mode": "drive", "max_minutes": 30}]
        score = score_proximity(listing, rules)
        assert score is not None
        assert abs(score - 0.0) < 1e-6  # 1.25× max → 0

    def test_proximity_omitted_when_unknown(self):
        listing = _listing(proximity=None)
        rules = [{"location": "downtown", "mode": "drive", "max_minutes": 30}]
        assert score_proximity(listing, rules) is None


class TestAmenityUnknown:
    def test_missing_text_amenity_is_unknown_when_description_empty(self):
        from rental_search_agent.preference_criteria import (
            AmenityFeature,
            match_amenity_feature,
        )

        listing = _listing(description="", ammenities="", parking_spaces=None)
        result = match_amenity_feature(
            listing, AmenityFeature("balcony", "Balcony", ("balcony",))
        )
        assert result.status == "unknown"
        assert result.score is None

    def test_missing_text_amenity_is_unmet_when_description_present(self):
        from rental_search_agent.preference_criteria import (
            AmenityFeature,
            match_amenity_feature,
        )

        listing = _listing(
            description="Bright apartment near the park. Updated kitchen.",
            ammenities="",
            parking_spaces=None,
        )
        result = match_amenity_feature(
            listing, AmenityFeature("balcony", "Balcony", ("balcony",))
        )
        assert result.status == "unmet"
        assert result.score == 0.0

    def test_description_mention_is_met(self):
        from rental_search_agent.preference_criteria import (
            AmenityFeature,
            match_amenity_feature,
        )

        listing = _listing(
            description="Private balcony and in-suite storage locker.",
            ammenities="",
            parking_spaces=None,
        )
        balcony = match_amenity_feature(
            listing, AmenityFeature("balcony", "Balcony", ("balcony",))
        )
        storage = match_amenity_feature(
            listing, AmenityFeature("storage", "Storage", ("storage", "locker"))
        )
        assert balcony.status == "met"
        assert storage.status == "met"

    def test_description_changes_amenity_and_match_ranking(self):
        prefs = EffectiveSearchPreferences(
            qualitative_preferences="must have balcony, parking, storage",
        )
        with_remarks = _listing(
            id="match",
            description="Corner unit with a balcony, underground parking, and a storage locker.",
            ammenities="",
            parking_spaces=None,
        )
        without_feature = _listing(
            id="miss",
            description="Updated kitchen and hardwood floors in a quiet building.",
            ammenities="",
            parking_spaces=None,
        )
        with patch(
            "rental_search_agent.match_scoring.embed_texts",
            side_effect=RuntimeError("skip semantic"),
        ):
            scored = score_listings_by_preferences(
                [without_feature, with_remarks],
                effective_prefs=prefs,
            )
        by_id = {row["id"]: row for row in scored}
        assert by_id["match"]["score_breakdown"]["components"]["amenity"] == 1.0
        assert by_id["miss"]["score_breakdown"]["components"]["amenity"] == 0.0
        assert scored[0]["id"] == "match"
        assert by_id["match"]["match_score"] > by_id["miss"]["match_score"]


class TestPlaceholderPrefs:
    def test_placeholder_does_not_trigger_semantic(self):
        listings = [_listing()]
        prefs = EffectiveSearchPreferences(
            budget_max=3000,
            qualitative_preferences="match my search preferences",
        )
        with patch("rental_search_agent.match_scoring.embed_texts") as emb:
            scored = score_listings_by_preferences(listings, effective_prefs=prefs)
            emb.assert_not_called()
        assert scored[0]["match_score"] is not None
        assert scored[0]["semantic_score"] is None
        assert "semantic" not in scored[0]["score_breakdown"]["included"]
        assert scored[0]["score_breakdown"].get("coverage") is not None


class TestAmenityExtract:
    def test_extract_features(self):
        feats = extract_amenity_features("I want a balcony, parking, and a gym")
        ids = {f.id for f in feats}
        assert "balcony" in ids
        assert "parking" in ids
        assert "gym" in ids

    def test_extracts_swimming_pool(self):
        feats = extract_amenity_features("balcony, parking, storage, swimming pool")
        ids = {f.id for f in feats}
        assert ids >= {"balcony", "parking", "storage", "pool"}
        assert extract_amenity_features("whirlpool tub") == []
        pool = next(f for f in feats if f.id == "pool")
        assert match_amenity_feature(
            _listing(description="Residents enjoy the shared outdoor pool.", ammenities=""),
            pool,
        ).status == "met"
        assert match_amenity_feature(
            _listing(description="Renovated kitchen with whirlpool tub.", ammenities=""),
            pool,
        ).status == "unmet"

    def test_extracts_new_amenity_vocabulary(self):
        text = (
            "washer/dryer in unit, washer/dryer in building, hot tub, sauna, spa, "
            "fire pit, BBQ, fireplace, luxury, solarium, roof deck, garden, patio, deck, porch, "
            "walk-in closet, ensuite bathroom, 3-piece bathroom, 4-piece bathroom"
        )
        ids = {f.id for f in extract_amenity_features(text)}
        assert ids >= {
            "laundry",
            "laundry_building",
            "hot_tub",
            "sauna",
            "spa",
            "fire_pit",
            "bbq",
            "fireplace",
            "luxury",
            "solarium",
            "roof_deck",
            "garden",
            "patio",
            "deck",
            "porch",
            "walk_in_closet",
            "ensuite_bathroom",
            "bath_3_piece",
            "bath_4_piece",
        }

    def test_closet_and_bathroom_amenity_synonyms(self):
        assert {f.id for f in extract_amenity_features("walk in closet")} == {"walk_in_closet"}
        assert {f.id for f in extract_amenity_features("WIC")} == {"walk_in_closet"}
        assert {f.id for f in extract_amenity_features("master ensuite")} == {"ensuite_bathroom"}
        assert {f.id for f in extract_amenity_features("ensuite")} == {"ensuite_bathroom"}
        assert {f.id for f in extract_amenity_features("ensuite laundry")} == {"laundry"}
        assert {f.id for f in extract_amenity_features("3pc bath")} == {"bath_3_piece"}
        assert {f.id for f in extract_amenity_features("four-piece bathroom")} == {"bath_4_piece"}
        assert "bath_4_piece" not in {f.id for f in extract_amenity_features("full bathroom")}
        both = {f.id for f in extract_amenity_features("4-piece ensuite")}
        assert both == {"ensuite_bathroom", "bath_4_piece"}
        assert "bath_3_piece" not in {f.id for f in extract_amenity_features("4-piece bathroom")}
        assert "bath_4_piece" not in {f.id for f in extract_amenity_features("3-piece bathroom")}

        closet = next(f for f in AMENITY_FEATURES if f.id == "walk_in_closet")
        ensuite = next(f for f in AMENITY_FEATURES if f.id == "ensuite_bathroom")
        three = next(f for f in AMENITY_FEATURES if f.id == "bath_3_piece")
        four = next(f for f in AMENITY_FEATURES if f.id == "bath_4_piece")
        listing = _listing(
            description="Primary bedroom with walk-in closet and a 4 piece ensuite.",
            ammenities="",
        )
        laundry_only = _listing(description="Bright suite with ensuite laundry.", ammenities="")
        assert match_amenity_feature(listing, closet).status == "met"
        assert match_amenity_feature(listing, ensuite).status == "met"
        assert match_amenity_feature(listing, four).status == "met"
        assert match_amenity_feature(listing, three).status == "unmet"
        assert match_amenity_feature(laundry_only, ensuite).status == "unmet"

    def test_laundry_in_unit_vs_building_extract(self):
        assert {f.id for f in extract_amenity_features("washer/dryer in unit")} == {"laundry"}
        assert {f.id for f in extract_amenity_features("in-suite laundry")} == {"laundry"}
        assert {f.id for f in extract_amenity_features("washer/dryer in building")} == {
            "laundry_building"
        }
        assert {f.id for f in extract_amenity_features("washer/dryer in the building")} == {
            "laundry_building"
        }
        assert {f.id for f in extract_amenity_features("washer and dryer in the building")} == {
            "laundry_building"
        }
        assert {f.id for f in extract_amenity_features("shared laundry")} == {"laundry_building"}
        both = {f.id for f in extract_amenity_features("in-suite laundry and laundry in building")}
        assert both == {"laundry", "laundry_building"}

    def test_laundry_in_unit_vs_building_listing_match(self):
        in_unit = next(f for f in AMENITY_FEATURES if f.id == "laundry")
        in_building = next(f for f in AMENITY_FEATURES if f.id == "laundry_building")
        suite = _listing(description="Bright home with in-suite laundry.", ammenities="")
        shared = _listing(description="Coin laundry in the building.", ammenities="Shared Laundry")
        the_building = _listing(
            description="Unit has washer/dryer in the building.",
            ammenities="",
        )
        and_the_building = _listing(
            description="Washer and dryer in the building available.",
            ammenities="",
        )
        generic = _listing(description="Includes washer and dryer.", ammenities="")
        assert match_amenity_feature(suite, in_unit).status == "met"
        assert match_amenity_feature(suite, in_building).status == "unmet"
        assert match_amenity_feature(shared, in_unit).status == "unmet"
        assert match_amenity_feature(shared, in_building).status == "met"
        assert match_amenity_feature(the_building, in_unit).status == "unmet"
        assert match_amenity_feature(the_building, in_building).status == "met"
        assert match_amenity_feature(and_the_building, in_unit).status == "unmet"
        assert match_amenity_feature(and_the_building, in_building).status == "met"
        assert match_amenity_feature(generic, in_unit).status == "met"
        assert match_amenity_feature(generic, in_building).status == "unmet"

    def test_patio_deck_porch_are_not_balcony(self):
        assert {f.id for f in extract_amenity_features("patio")} == {"patio"}
        assert {f.id for f in extract_amenity_features("private deck")} == {"deck"}
        assert {f.id for f in extract_amenity_features("covered porch")} == {"porch"}
        assert {f.id for f in extract_amenity_features("balcony")} == {"balcony"}

    def test_roof_deck_does_not_also_extract_generic_deck_or_patio(self):
        assert {f.id for f in extract_amenity_features("roof deck")} == {"roof_deck"}
        assert {f.id for f in extract_amenity_features("rooftop patio")} == {"roof_deck"}
        deck = next(f for f in AMENITY_FEATURES if f.id == "deck")
        patio = next(f for f in AMENITY_FEATURES if f.id == "patio")
        roof = _listing(description="Huge roof deck with city views.", ammenities="")
        assert match_amenity_feature(roof, deck).status == "met"
        assert match_amenity_feature(roof, patio).status == "unmet"

    def test_synonyms_and_false_positives(self):
        assert {f.id for f in extract_amenity_features("jacuzzi and steam room")} >= {"hot_tub", "sauna"}
        assert {f.id for f in extract_amenity_features("sunroom and verandah")} >= {"solarium", "porch"}
        assert {f.id for f in extract_amenity_features("community garden")} == {"garden"}
        assert "spa" not in {f.id for f in extract_amenity_features("lots of space")}
        assert "fireplace" not in {f.id for f in extract_amenity_features("fire pit")}
        assert "fire_pit" not in {f.id for f in extract_amenity_features("gas fireplace")}
        luxury = next(f for f in AMENITY_FEATURES if f.id == "luxury")
        vinyl = _listing(description="New luxury vinyl plank flooring throughout.", ammenities="")
        upscale = _listing(description="Upscale finishes in a luxury building.", ammenities="")
        vinyl_and_amenities = _listing(
            description="luxury vinyl flooring and luxury amenities throughout.",
            ammenities="",
        )
        assert match_amenity_feature(vinyl, luxury).status == "unmet"
        assert match_amenity_feature(upscale, luxury).status == "met"
        assert match_amenity_feature(vinyl_and_amenities, luxury).status == "met"


class TestScoreListings:
    def test_structural_only_no_embedding(self):
        listings = [
            _listing(id="a", price=2000, bedrooms=2),
            _listing(id="b", price=3500, bedrooms=1),
        ]
        prefs = EffectiveSearchPreferences(budget_max=3000, min_bedrooms=2)
        with patch("rental_search_agent.match_scoring.embed_texts") as emb:
            scored = score_listings_by_preferences(
                listings,
                preferences_text="",
                effective_prefs=prefs,
            )
            emb.assert_not_called()
        assert scored[0]["match_score"] is not None
        assert scored[0]["id"] == "a"
        assert scored[0]["match_score"] >= scored[1]["match_score"]
        assert "score_breakdown" in scored[0]
        assert "structural" in scored[0]["score_breakdown"]["included"]
        assert "semantic" not in scored[0]["score_breakdown"]["included"]

    def test_semantic_failure_omits_semantic_keeps_others(self):
        listings = [_listing()]
        prefs = EffectiveSearchPreferences(
            budget_max=3000,
            qualitative_preferences="balcony and parking",
        )
        with patch(
            "rental_search_agent.match_scoring.embed_texts",
            side_effect=RuntimeError("embed down"),
        ):
            scored = score_listings_by_preferences(
                listings, effective_prefs=prefs
            )
        assert scored[0]["match_score"] is not None
        assert scored[0]["semantic_score"] is None
        assert "semantic" not in scored[0]["score_breakdown"]["included"]
        assert "amenity" in scored[0]["score_breakdown"]["included"] or "structural" in scored[0][
            "score_breakdown"
        ]["included"]

    def test_listing_roundtrip_preserves_scores(self):
        listings = [_listing()]
        prefs = EffectiveSearchPreferences(budget_max=3000, min_bedrooms=2)
        scored = score_listings_by_preferences(listings, effective_prefs=prefs)
        model = Listing.model_validate(scored[0])
        assert model.match_score == scored[0]["match_score"]
        assert model.score_breakdown is not None
        dumped = model.model_dump()
        assert dumped["match_score"] == scored[0]["match_score"]
        assert dumped["score_breakdown"]["components"]["structural"] is not None


class TestScoringConfig:
    def test_default_weights(self):
        weights = get_score_weights()
        assert weights == DEFAULT_WEIGHTS
        assert weights["direction"] == 0.12
        assert abs(sum(weights.values()) - 1.12) < 1e-6


class TestHouseCategoryCanonicalMatch:
    def test_house_does_not_match_townhouse(self):
        prefs = EffectiveSearchPreferences(house_categories=["House"])
        listing = _listing(house_category="Row / Townhouse")
        item = next(c for c in build_structural_checklist(prefs, listing) if c.id == "house_category")
        assert item.status == "unmet"
        assert score_structural(prefs, listing) == 0.0

    def test_house_matches_house(self):
        prefs = EffectiveSearchPreferences(house_categories=["House"])
        listing = _listing(house_category="House")
        item = next(c for c in build_structural_checklist(prefs, listing) if c.id == "house_category")
        assert item.status == "met"
        assert score_structural(prefs, listing) == 1.0


class TestDenNotDoubleCounted:
    def test_amenity_skips_den_when_required_structurally(self):
        listing = _listing(has_den=True, description="has a den")
        feats = extract_amenity_features("need a den")
        assert any(f.id == "den" for f in feats)
        assert score_amenity(listing, feats) == 1.0
        assert score_amenity(listing, feats, skip_ids={"den"}) is None

    def test_score_listings_omits_amenity_den_when_require_den(self):
        listing = _listing(has_den=True, description="has a den")
        prefs = EffectiveSearchPreferences(require_den=True, qualitative_preferences="den")
        scored = score_listings_by_preferences([listing], effective_prefs=prefs)
        included = scored[0]["score_breakdown"]["included"]
        assert "structural" in included
        assert "amenity" not in included
        den_rows = [c for c in scored[0]["score_breakdown"]["checklist"] if c["id"] == "den"]
        assert len(den_rows) == 1


class TestUnknownPrice:
    """The listing source gives 0 when it does not know the price."""

    prefs = EffectiveSearchPreferences(budget_max=2900)

    def test_is_not_within_budget(self):
        (item,) = build_structural_checklist(self.prefs, _listing(price=0))
        assert (item.id, item.status, item.score, item.observed) == ("budget", "unknown", None, None)

    def test_does_not_count_towards_the_score(self):
        assert score_structural(self.prefs, _listing(price=0)) is None
