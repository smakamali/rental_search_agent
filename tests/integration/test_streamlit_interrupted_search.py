"""A click during a run stops Streamlit's script. Homes already paid for must survive it."""

from unittest.mock import patch

from streamlit.runtime.scriptrunner import get_script_run_ctx

from rental_search_agent.models import RentalSearchResponse
from tests.fixtures.app_harness import FakeBackend, fake_scores, press, running_app
from tests.fixtures.sample_data import sample_listings

PREFS = {"location": "Vancouver", "listing_type": "for_rent", "min_bedrooms": "1", "qualitative_preferences": "balcony"}


class CityBackend(FakeBackend):
    """Homes whose ids name the city they were fetched for."""

    def search(self, filters):
        self.calls.append(filters)
        homes = [x.model_copy(update={"id": f"{filters.location}-{x.id}"}) for x in self.listings]
        return RentalSearchResponse(listings=homes, total_count=len(homes))


def click_while_scoring(listings, **_kwargs):
    get_script_run_ctx().script_requests.request_stop()
    return fake_scores(listings)


def test_click_while_ranking_a_second_search_keeps_the_new_homes(tmp_path, monkeypatch):
    backend = CityBackend(sample_listings(2))
    with running_app(tmp_path, monkeypatch, prefs=PREFS, backend=backend) as (app, _):
        press(app, "Search with preferences")
        app.text_input(key="pref_location").set_value("Burnaby")
        with patch(
            "rental_search_agent.preference_apply.score_listings_by_preferences",
            side_effect=click_while_scoring,
        ):
            press(app, "Search")
        app.run()
        press(app, "Search")
        assert not app.exception
        assert len(backend.calls) == 2  # Vancouver, then Burnaby once
        assert [x["id"] for x in app.session_state["display_list"]] == [
            "Burnaby, BC-mls-001",
            "Burnaby, BC-mls-002",
        ]
