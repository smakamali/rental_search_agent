"""Which homes are shown, and in what order."""

from unittest.mock import patch

from rental_search_agent.models import ProximityRule
from rental_search_agent.preference_apply import make_rental_search_tool_messages
from rental_search_agent.workflows.display import listings_for_display, sort_by_match_score
from rental_search_agent.workflows.state import SearchState
from tests.fixtures.sample_data import sample_listing

PARSE = "rental_search_agent.workflows.display.parse_proximity_preferences"
RULE = ProximityRule(location="downtown", mode="drive", max_minutes=15)


def home(id, minutes, score=None):
    base = sample_listing(id=id).model_dump()
    return {**base, "rank": int(id), "match_score": score,
            "proximity": {"downtown|drive": {"duration_min": minutes, "distance_km": 5}}}


def enriched(**kwargs):
    return SearchState(display_list=[home("1", 10, 0.5), home("2", 20, 0.9), home("3", 12, 0.8)],
                       display_source="enrich", **kwargs)


def test_commute_limit_applies_and_rules_are_returned_for_reuse():
    with patch(PARSE, return_value=[RULE]) as parse:
        first = listings_for_display(enriched(), "15 min to downtown")
        again = listings_for_display(enriched(), "15 min to downtown", parsed_rules=first.parsed_rules)
    assert [x["id"] for x in first.listings] == [x["id"] for x in again.listings] == ["3", "1"]
    assert parse.call_count == 1


def test_changed_commute_text_is_parsed_again():
    with patch(PARSE, return_value=[RULE]) as parse:
        listings_for_display(enriched(), "new text", parsed_rules=("old text", [RULE]))
    assert parse.call_count == 1


def test_unparsed_commute_keeps_every_home_and_warns():
    with patch(PARSE, side_effect=ValueError("nonsense")):
        shown = listings_for_display(enriched(), "near the good place")
    assert len(shown.listings) == 3
    assert shown.warning == "Could not parse proximity preferences; showing results unfiltered."


def test_explicit_sort_is_left_alone():
    shown = listings_for_display(enriched(last_sort_by="price"), "")
    assert [x["id"] for x in shown.listings] == ["1", "2", "3"]


def test_raw_listings_are_recovered_from_the_conversation():
    messages = make_rental_search_tool_messages({"location": "Vancouver"}, {"listings": [home("1", 10)]})
    assert [x["id"] for x in SearchState(messages=messages).raw_listings()] == ["1"]


def test_commute_filter_preserves_rank_across_filter_roundtrip():
    rule = ProximityRule(location="downtown", mode="drive", max_minutes=30)
    listings = [
        {
            "id": "a",
            "title": "A",
            "url": "https://x.com/a",
            "address": "1 A St",
            "price": 2000,
            "bedrooms": 1,
            "rank": 1,
            "proximity": {"downtown|drive": {"duration_min": 10, "distance_km": 5}},
        },
        {
            "id": "b",
            "title": "B",
            "url": "https://x.com/b",
            "address": "2 B St",
            "price": 2200,
            "bedrooms": 1,
            "rank": 2,
            "proximity": {"downtown|drive": {"duration_min": 20, "distance_km": 12}},
        },
    ]
    state = SearchState(display_list=listings, display_source="enrich")
    with patch(PARSE, return_value=[rule]):
        result = listings_for_display(state, "30 min drive to downtown").listings
    result_by_id = {lst["id"]: lst for lst in result}
    assert result_by_id["a"]["rank"] == 1
    assert result_by_id["b"]["rank"] == 2


class TestSortByMatchScore:
    """Regression tests for the display-only default sort-by-match-score behavior."""

    def test_sorts_descending_by_semantic_score(self):
        listings = [
            {"id": "a", "rank": 1, "semantic_score": 0.2},
            {"id": "b", "rank": 2, "semantic_score": 0.9},
            {"id": "c", "rank": 3, "semantic_score": 0.5},
        ]
        result = sort_by_match_score(listings)
        assert [lst["id"] for lst in result] == ["b", "c", "a"]

    def test_listings_missing_score_sort_last(self):
        listings = [
            {"id": "a", "rank": 1, "semantic_score": 0.4},
            {"id": "b", "rank": 2},
            {"id": "c", "rank": 3, "semantic_score": 0.8},
        ]
        result = sort_by_match_score(listings)
        assert [lst["id"] for lst in result] == ["c", "a", "b"]

    def test_no_scores_leaves_order_unchanged(self):
        listings = [{"id": "a", "rank": 1}, {"id": "b", "rank": 2}]
        result = sort_by_match_score(listings)
        assert [lst["id"] for lst in result] == ["a", "b"]

    def test_does_not_mutate_rank_field(self):
        # Display-only sort: 'rank' (used for "listing N" LLM references) must survive
        # unchanged even though displayed order changes.
        listings = [
            {"id": "a", "rank": 1, "semantic_score": 0.1},
            {"id": "b", "rank": 2, "semantic_score": 0.9},
        ]
        result = sort_by_match_score(listings)
        result_by_id = {lst["id"]: lst for lst in result}
        assert result_by_id["a"]["rank"] == 1
        assert result_by_id["b"]["rank"] == 2

    def test_prefers_match_score_over_semantic_score(self):
        listings = [
            {"id": "a", "rank": 1, "match_score": 0.2, "semantic_score": 0.99},
            {"id": "b", "rank": 2, "match_score": 0.8, "semantic_score": 0.1},
        ]
        result = sort_by_match_score(listings)
        assert [lst["id"] for lst in result] == ["b", "a"]

    def test_invalid_scores_do_not_crash_or_reorder(self):
        listings = [
            {"id": "a", "rank": 1, "match_score": "n/a"},
            {"id": "b", "rank": 2, "match_score": 0.5},
        ]
        result = sort_by_match_score(listings)
        assert [lst["id"] for lst in result] == ["b", "a"]
