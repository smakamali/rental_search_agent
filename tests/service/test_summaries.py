"""What is made for one home on request: a summary by the model, and the route of a trip."""

import json
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import UUID

import pytest
from sqlalchemy import func, select, update

from rental_search_agent.db.limits import set_paused
from rental_search_agent.db.models import Run, Search, Summary, UsageEvent
from rental_search_agent.db.runs import recover
from rental_search_agent.db.searches import save_state
from rental_search_agent.db.state_codec import state_from_json, state_to_json
from rental_search_agent.worker.main import Worker
from tests.fixtures.scripted_model import ScriptedModel
from tests.fixtures.service_data import CRITERIA, TRIP_KEY, searched_state

WRITTEN = {"ai_listing_summary": "A bright two bedroom.", "key_matches": ["Two bedrooms"], "key_gaps": ["No balcony"]}
SUMMARY = {"text": "A bright two bedroom.", "matches": ["Two bedrooms"], "gaps": ["No balcony"]}


@pytest.fixture
def worker(settings, sessions):
    return Worker(settings, sessions)


@pytest.fixture
def model():
    """Writes the same summary each time. ``calls`` is what it was sent."""
    scripted = ScriptedModel(answer=lambda _sent: json.dumps(WRITTEN))
    with patch("rental_search_agent.listing_analysis.get_llm_client_and_model", return_value=(scripted, "m")):
        yield scripted


@pytest.fixture
def ask(ann):
    ann.found_homes()

    def post(listing_id="mls-1", client=None):
        return (client or ann.client).post(f"/api/searches/{ann.search_id}/listings/{listing_id}/summary")

    return post


@pytest.fixture
def made(ask, worker, model):
    """Ask, let the worker write it, and ask again."""

    def make(**how):
        answer = ask(**how).json()
        if answer["run_id"]:
            assert answer["summary"] is None and worker.run_one() is True
            answer = ask(**how).json()
        return answer

    return make


def _change(sessions, **criteria):
    with sessions.begin() as db:
        db.execute(update(Search).values(criteria={**CRITERIA, **criteria}))


def _edit_state(sessions, change):
    with sessions.begin() as db:
        search = db.scalar(select(Search))
        state = state_to_json(state_from_json(search.state))
        change(state)
        search.state = state


def _used(sessions, kind="summary"):
    with sessions() as db:
        return db.scalar(select(func.coalesce(func.sum(UsageEvent.units), 0)).filter_by(kind=kind))


def test_written_once_and_then_reused(made, model, sessions):
    assert made() == {"summary": SUMMARY, "run_id": None}
    assert made() == {"summary": SUMMARY, "run_id": None}
    assert (len(model.calls), _used(sessions)) == (1, 1)
    assert made(listing_id="mls-2")["summary"] == SUMMARY
    assert (len(model.calls), _used(sessions)) == (2, 2)


def test_the_model_reads_the_listing_and_the_wishes_but_no_trip_times(made, model, sessions):
    _change(sessions, qualitative_preferences="a balcony", preferred_directions=["S"])
    _edit_state(sessions, lambda s: s["messages"].append({"role": "user", "content": "I have a cat"}))
    made()
    prompt = model.calls[0]["messages"][-1]["content"]
    assert all(words in prompt for words in ("101 Main St", "a balcony", "South", "Rent up to $2,900", "I have a cat"))
    assert "23" not in prompt and "Waterfront" not in prompt


def test_only_the_newest_of_a_long_conversation_is_read(made, model, sessions):
    def talk(state):
        state["messages"] += [{"role": "user", "content": f"old {'x' * 1500}"}, {"role": "user", "content": f"{'y' * 1500} new"}]

    _edit_state(sessions, talk)
    made()
    prompt = model.calls[0]["messages"][-1]["content"]
    assert prompt.count("x") < 600 and prompt.endswith("new")


@pytest.mark.parametrize(
    "change",
    [
        lambda s: _change(s, qualitative_preferences="a balcony"),
        lambda s: _change(s, budget_max=2500),
        lambda s: _edit_state(s, lambda state: state["messages"].append({"role": "user", "content": "I have a cat"})),
        lambda s: _edit_state(s, lambda state: state["display_list"][0].update(price=2450)),
    ],
)
def test_written_again_when_the_question_changed(made, model, sessions, change):
    made()
    change(sessions)
    assert made()["summary"] == SUMMARY
    assert len(model.calls) == 2


def test_a_new_ranking_or_a_new_trip_keeps_it(made, model, sessions):
    made()
    _edit_state(sessions, lambda s: s["display_list"][0].update(rank=7, match_score=0.1, proximity=None, score_breakdown=None))
    _change(sessions, proximity_preferences="30 min to UBC")
    made()
    assert len(model.calls) == 1


def test_asked_for_twice_it_is_written_once(ask, sessions):
    first, again = ask().json(), ask().json()
    assert first == again and first["run_id"] and _used(sessions) == 1
    assert ask(listing_id="mls-2").json()["run_id"] != first["run_id"]


def test_it_can_be_written_while_something_runs_and_the_other_way_round(ask, ann, worker, model):
    assert ann.run(budget_max=2500).status_code == 202
    assert ask().json()["run_id"]
    ann.finish_runs()
    assert ask(listing_id="mls-2").json()["run_id"]
    assert ann.run(budget_max=2500).status_code == 202
    view = ann.client.get(f"/api/searches/{ann.search_id}").json()
    assert view["active_run"]["action"] == "search"


def test_the_limit(ask, sessions, settings):
    with sessions.begin() as db:
        user_id = db.scalar(select(Search.user_id))
        db.add(UsageEvent(user_id=user_id, kind="summary", units=settings.summaries_user, created_at=datetime.now(timezone.utc)))
    response = ask()
    assert (response.status_code, response.json()["code"]) == (429, "limit_reached")


@pytest.mark.parametrize("said", [RuntimeError("quota sk-1"), "not json", "{}"])
def test_a_failure_costs_nothing_and_can_be_tried_again(ask, worker, sessions, said, caplog):
    broken = ScriptedModel(answer=lambda _sent: said)
    run_id = ask().json()["run_id"]
    with patch("rental_search_agent.listing_analysis.get_llm_client_and_model", return_value=(broken, "m")):
        worker.run_one()
    with sessions() as db:
        run = db.get(Run, UUID(run_id))
        assert (run.status, run.error_code) == ("failed", "assistant_unavailable")
        assert db.scalar(select(func.count()).select_from(Summary)) == 0
    assert _used(sessions) == 0 and "sk-1" not in caplog.text
    assert ask().json()["run_id"] not in (None, run_id)


def test_one_that_no_worker_started_costs_nothing(ask, sessions):
    ask()
    with sessions.begin() as db:
        recover(db, datetime.now(timezone.utc) + timedelta(minutes=3))
    assert _used(sessions) == 0


def test_not_while_paused_but_a_written_one_is_shown(made, ask, sessions):
    made()
    with sessions.begin() as db:
        set_paused(db, True)
    assert ask().json()["summary"] == SUMMARY
    assert ask(listing_id="mls-2").json() == {"code": "paused"}


def test_unknown_homes_and_other_peoples(ask, client_for, sessions):
    assert ask(listing_id="nope").status_code == 404
    assert ask(client=client_for("b@x.com")).status_code == 404
    with sessions.begin() as db:
        db.execute(update(Search).values(content_expires_at=datetime.now(timezone.utc)))
    assert ask().status_code == 404


def test_homes_that_are_gone_are_not_written_about(ask, ann, worker, model, sessions):
    ask()
    with sessions.begin() as db:
        state = searched_state()
        state.display_list[:] = state.display_list[1:]
        save_state(db.scalar(select(Search)), state, criteria=CRITERIA, needs=None, warnings=[], now=datetime.now(timezone.utc), content_days=None)
    assert worker.run_one() is True
    assert model.calls == [] and _used(sessions) == 0


def test_a_summary_leaves_the_rest_of_the_screen_alone(ask, ann, worker, model):
    before = ann.client.get(f"/api/searches/{ann.search_id}").json()
    ask()
    worker.run_one()
    assert ann.client.get(f"/api/searches/{ann.search_id}").json() == before


def test_homes_say_what_stands_out(ann, ask):
    home = ann.client.get(f"/api/searches/{ann.search_id}").json()["homes"][0]
    assert {"title": "Within budget", "body": "$2,600 ≤ $2,900"} in home["highlights"]
    assert all(set(h) == {"title", "body"} for h in home["highlights"])


# --- Routes ---------------------------------------------------------------

ROUTE = {
    "minutes": 22,
    "parts": [
        {"mode": "walk", "minutes": 8, "line": None, "from_stop": None, "to_stop": None, "path": ["a"]},
        {"mode": "transit", "minutes": 14, "line": "Expo Line", "from_stop": "A", "to_stop": "B", "path": ["b"]},
    ],
}


@pytest.fixture
def route(ann):
    ann.found_homes()

    def post(trip=TRIP_KEY, listing_id="mls-1", found=ROUTE):
        with patch("rental_search_agent.api.listings.route_to", return_value=found) as google:
            response = ann.client.post(
                f"/api/searches/{ann.search_id}/listings/{listing_id}/route", json={"trip": trip}
            )
        post.asked = google.call_args
        return response

    return post


def test_the_route_of_a_trip(route, sessions):
    assert route().json() == ROUTE
    assert route.asked.args == (49.2, -123.1, "Waterfront Station", "transit")
    assert _used(sessions, "route") == 1


@pytest.mark.parametrize("where", [{"trip": "UBC|transit"}, {"trip": "nonsense"}, {"listing_id": "nope"}])
def test_only_trips_the_home_has(route, sessions, where):
    assert route(**where).status_code == 404 and route.asked is None
    assert _used(sessions, "route") == 0


def test_a_route_google_does_not_have_costs_nothing(route, sessions):
    response = route(found=None)
    assert (response.status_code, response.json()) == (502, {"code": "route_unavailable"})
    assert _used(sessions, "route") == 0


def test_the_route_limit(route, sessions, settings):
    with sessions.begin() as db:
        user_id = db.scalar(select(Search.user_id))
        db.add(UsageEvent(user_id=user_id, kind="route", units=settings.routes_user, created_at=datetime.now(timezone.utc)))
    assert route().status_code == 429 and route.asked is None


def test_no_route_while_paused(route, sessions):
    with sessions.begin() as db:
        set_paused(db, True)
    assert route().json() == {"code": "paused"} and route.asked is None


def test_no_connection_is_held_while_google_is_asked(route, ann, engine):
    def look(*_args):
        look.open = engine.pool.checkedout()
        return ROUTE

    with patch("rental_search_agent.api.listings.route_to", side_effect=look):
        ann.client.post(f"/api/searches/{ann.search_id}/listings/mls-1/route", json={"trip": TRIP_KEY})
    assert look.open == 0
