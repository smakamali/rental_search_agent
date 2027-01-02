"""The homes on screen as a file."""

import csv
import io
from datetime import datetime, timezone

import pytest
from openpyxl import load_workbook
from sqlalchemy import select

from rental_search_agent.db.models import Search
from rental_search_agent.db.searches import save_state
from rental_search_agent.db.summaries import keep_summary, question_about
from tests.fixtures.service_data import CRITERIA, TRIP_KEY, searched_state

WRITTEN = {"text": "Bright and quiet.", "matches": ["Two bedrooms"], "gaps": ["No balcony"]}


@pytest.fixture
def export(ann, sessions):
    """Saves the homes after ``change`` and downloads them."""

    def download(change=lambda homes: None, **query):
        state = searched_state(3)
        change(state.display_list)
        with sessions.begin() as db:
            save_state(
                db.scalar(select(Search)), state, criteria=CRITERIA, needs=None, warnings=[],
                now=datetime.now(timezone.utc), content_days=30,
            )
        return ann.client.get(f"/api/searches/{ann.search_id}/export", params={"format": "csv", "sort": "match", **query})

    return download


def _rows(response):
    return list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))


def test_csv(export):
    response = export()
    assert response.status_code == 200 and response.headers["content-type"].startswith("text/csv")
    assert response.headers["content-disposition"].startswith('attachment; filename="property_search_')
    assert response.headers["cache-control"] == "no-store"
    rows = _rows(response)
    assert [row["Rank"] for row in rows] == ["1", "2", "3"]
    assert {row["Listing Agent"] for row in rows} == {""} and "604-555" not in response.text


def test_excel_says_what_was_searched(export):
    book = load_workbook(io.BytesIO(export(format="xlsx").content))
    text = "\n".join(str(cell) for sheet in book for row in sheet.iter_rows(values_only=True) for cell in row if cell)
    assert "Vancouver, BC" in text and "2900" in text and "Price: low to high" not in text


def test_the_order_is_the_one_on_screen(export):
    def change(homes):
        homes[0].update(price=3000, proximity={TRIP_KEY: {"distance_km": 1, "duration_min": 30}})
        homes[1].update(price=0, proximity=None)  # the source gives 0 when it does not know
        homes[2].update(price=2000, proximity={TRIP_KEY: {"distance_km": 1, "duration_min": 10}})

    ranks = lambda sort: [row["Rank"] for row in _rows(export(change, sort=sort))]  # noqa: E731
    assert (ranks("price"), ranks("commute"), ranks("match")) == (["3", "1", "2"], ["3", "1", "2"], ["1", "2", "3"])


def test_homes_that_match_equally_follow_their_rank(export):
    def same(homes):
        for home in homes:
            home["match_score"] = 0.801 + home["rank"] / 1000  # all 80% on screen

    assert [row["Rank"] for row in _rows(export(same))] == ["1", "2", "3"]


def test_written_summaries_are_in_it_while_they_still_fit(export, sessions, ann):
    export()
    with sessions.begin() as db:
        search = db.scalar(select(Search))
        for listing_id, fingerprint in (("mls-1", question_about(search, "mls-1").fingerprint), ("mls-2", "old")):
            keep_summary(db, search.id, listing_id, fingerprint, WRITTEN)
    rows = {row["MLS Number"] or row["Rank"]: row for row in _rows(export())}
    assert sorted(row["AI Listing Summary"] for row in rows.values()) == ["", "", "Bright and quiet."]


def test_a_listing_cannot_run_a_formula(export):
    rows = _rows(export(lambda homes: homes[0].update(address='=HYPERLINK("http://evil")', description="@SUM(1)")))
    assert not [cell for row in rows for cell in row.values() if cell and cell[0] in "=@"]


def test_nothing_to_export(ann, export):
    assert ann.client.get(f"/api/searches/{ann.search_id}/export?format=csv").json() == {"code": "not_ready"}
    assert export(lambda homes: homes.clear()).status_code == 422
    assert export(format="pdf").status_code == 422


def test_someone_elses(export, ann, client_for):
    export()
    assert client_for("b@x.com").get(f"/api/searches/{ann.search_id}/export?format=csv").status_code == 404
