"""What a listing is compared with, and how a failed comparison is reported."""

from unittest.mock import patch

import pytest

from rental_search_agent.preference_apply import make_rental_search_tool_messages
from rental_search_agent.workflows.analysis import prepare_analysis, run_analysis


@pytest.mark.parametrize("prefs, text", [
    ({"qualitative_preferences": "balcony"}, "balcony"),
    ({"proximity_preferences": "15 min to work"}, "Proximity: 15 min to work"),
    ({"preferred_directions": "west"}, "Facing: West"),
    ({"qualitative_preferences": "balcony", "proximity_preferences": "15 min to work", "preferred_directions": "west"},
     "balcony\n\nProximity: 15 min to work\n\nFacing: West"),
    ({"budget_max": "3000"}, "Match my search preferences"),
])
def test_preference_text(prefs, text):
    assert prepare_analysis(prefs, []).preferences_text == text


def test_nothing_to_compare():
    assert prepare_analysis({"location": "Vancouver", "listing_type": "for_rent"}, []) is None


def test_chat_criteria_win_and_placeholder_text_is_not_scored():
    messages = make_rental_search_tool_messages({"location": "Vancouver", "price_max": 2500}, {"listings": []})
    prefs = {"budget_max": "3000", "qualitative_preferences": "Match my search preferences"}
    effective = prepare_analysis(prefs, messages).effective_prefs
    assert effective.budget_max == 2500
    assert effective.qualitative_preferences == ""


def test_run_passes_inputs_through_and_reports_failure():
    inputs = prepare_analysis({"qualitative_preferences": "balcony"}, [])
    target = "rental_search_agent.workflows.analysis.analyze_listing_against_preferences"
    with patch(target, return_value={"match_score_pct": 80}) as analyze:
        assert run_analysis({"id": "1"}, inputs) == {"match_score_pct": 80}
    assert analyze.call_args.args == ({"id": "1"}, "balcony")
    assert analyze.call_args.kwargs["conversation_context"] is None
    assert analyze.call_args.kwargs["effective_prefs"] is inputs.effective_prefs
    with patch(target, side_effect=ValueError("no score")):
        assert run_analysis({"id": "1"}, inputs) == {"error": "no score"}
