from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import func, select, update

from rental_search_agent.db.limits import set_paused
from rental_search_agent.db.models import Run, Search, UsageEvent, User
from rental_search_agent.db.searches import save_state
from tests.fixtures.service_data import CRITERIA, searched_state


class Person:
    """Someone at their screen, with one search open."""

    def __init__(self, client, sessions):
        self.client, self.sessions = client, sessions
        self.search_id = client.post("/api/searches").json()["id"]

    def found_homes(self, now=None):
        """Homes for CRITERIA, which are in Vancouver."""
        now = now or datetime.now(timezone.utc)
        with self.sessions.begin() as db:
            search = db.get(Search, self.search_id)
            save_state(search, searched_state(), criteria=CRITERIA, needs=None, warnings=[], now=now, content_days=30)
            search.active_at = now
        return self

    def run(self, action="search", key=None, version=None, search_id=None, **criteria):
        if version is None:
            version = self.client.get(f"/api/searches/{self.search_id}").json()["version"]
        return self.client.post(
            f"/api/searches/{search_id or self.search_id}/runs",
            headers={"Idempotency-Key": key or str(uuid4())},
            json={"action": action, "criteria": {**CRITERIA, **criteria}, "base_version": version},
        )

    def finish_runs(self):
        with self.sessions.begin() as db:
            db.execute(update(Run).values(status="succeeded"))

    def usage(self):
        with self.sessions() as db:
            return [tuple(row) for row in db.execute(select(UsageEvent.kind, UsageEvent.units).order_by(UsageEvent.id))]

    def runs(self):
        with self.sessions() as db:
            return db.scalar(select(func.count()).select_from(Run))


@pytest.fixture
def ann(client_for, sessions):
    return Person(client_for("a@x.com"), sessions)


def _problem(response):
    return response.status_code, response.json()["code"]


def test_a_first_search_is_queued_and_charged_by_city(ann, sessions):
    response = ann.run(cities=["Vancouver, BC", "Burnaby, BC"])
    assert response.status_code == 202
    with sessions() as db:
        run = db.scalars(select(Run)).one()
    assert response.json() == {"run_id": str(run.id)}
    assert (run.kind, run.status, run.criteria) == ("search", "queued", {**CRITERIA, "cities": ["Vancouver, BC", "Burnaby, BC"]})
    assert ann.usage() == [("city_search", 2)]


def test_the_same_key_twice_is_one_run_and_one_charge(ann):
    first, second = ann.run(key="k"), ann.run(key="k")
    assert first.json() == second.json() and second.status_code == 202
    ann.finish_runs()
    assert ann.run(key="k").json() == first.json()
    assert (ann.runs(), ann.usage()) == (1, [("city_search", 1)])


def test_a_key_is_for_one_search(ann, client_for, sessions):
    ann.run(key="k")
    other = Person(ann.client, sessions)
    assert other.search_id != ann.search_id
    assert _problem(other.run(key="k")) == (409, "stale")
    assert Person(client_for("b@x.com"), sessions).run(key="k").status_code == 202


def test_a_second_run_is_told_which_one_is_active(ann):
    active = ann.run().json()["run_id"]
    second = ann.run()
    assert (second.status_code, second.json()) == (409, {"code": "busy", "run_id": active})
    assert ann.usage() == [("city_search", 1)]


def test_an_old_tab_is_told_to_reload(ann):
    ann.found_homes()
    assert _problem(ann.run(version=0, budget_max=2000)) == (409, "stale")
    assert (ann.runs(), ann.usage()) == (0, [])


def test_update_ranking_never_turns_into_a_paid_search(ann):
    ann.found_homes()
    assert _problem(ann.run("rerank", cities=["Vancouver, BC", "Burnaby, BC"])) == (409, "stale")
    assert (ann.runs(), ann.usage()) == (0, [])


def test_update_ranking_after_the_homes_expired_is_refused(ann):
    ann.found_homes(now=datetime.now(timezone.utc) - timedelta(days=31))
    assert _problem(ann.run("rerank", version=1)) == (409, "stale")


def test_a_search_that_only_needs_ranking_is_refused(ann):
    """Otherwise someone is told new listings are coming, and none do."""
    ann.found_homes()
    assert _problem(ann.run("search", qualitative_preferences="quiet")) == (409, "stale")


def test_ranking_does_not_use_a_city_search(ann):
    ann.found_homes()
    assert ann.run("rerank", qualitative_preferences="quiet").status_code == 202
    assert ann.usage() == [("ranking", 1)]


def test_cities_that_are_one_search_are_charged_once(ann):
    assert ann.run(cities=["City of North Vancouver", "District of North Vancouver"]).status_code == 202
    assert ann.usage() == [("city_search", 1)]


def test_a_region_is_charged_for_every_city_in_it(ann):
    assert ann.run(cities=["Metro Vancouver"]).status_code == 202
    ((_, units),) = ann.usage()
    assert units > 15


def test_over_the_limit(ann, settings):
    with ann.sessions.begin() as db:
        user_id = db.scalars(select(User.id)).one()
        db.add(UsageEvent(user_id=user_id, kind="city_search", units=settings.city_searches_user - 1))
    response = ann.run(cities=["Vancouver, BC", "Burnaby, BC"])
    assert (response.status_code, response.json()) == (429, {"code": "limit_reached", "scope": "user", "needed": 2, "left": 1})
    assert ann.runs() == 0


@pytest.mark.parametrize("change", [{"cities": []}, {"min_bedrooms": None}, {"min_bedrooms": 3, "max_bedrooms": 1}])
def test_criteria_that_cannot_be_searched_are_not_ready(ann, change):
    assert _problem(ann.run(**change)) == (422, "not_ready")
    assert (ann.runs(), ann.usage()) == (0, [])


def test_pause_stops_new_runs(ann, sessions):
    ann.found_homes()
    with sessions.begin() as db:
        set_paused(db, True)
    for response in (ann.run(cities=["Burnaby, BC"]), ann.run("rerank")):
        assert _problem(response) == (503, "paused")
    assert (ann.runs(), ann.usage()) == (0, [])


def test_another_persons_search_cannot_be_run(ann, client_for, sessions):
    bob = Person(client_for("b@x.com"), sessions)
    for search_id in (ann.search_id, str(uuid4()), "sample-rent"):
        assert _problem(bob.run(search_id=search_id)) == (404, "not_found")
    assert (bob.runs(), bob.usage()) == (0, [])


@pytest.mark.parametrize(
    "change",
    [
        {"cities": ["Vancouver, BC"] * 26},
        {"cities": ["x" * 201]},
        {"cities": ["Vancouver; Burnaby"]},
        {"cities": [" "]},
        {"budget_max": -1},
        {"budget_max": 1e300},
        {"min_bedrooms": 1.5},
        {"min_bathrooms": -1},
        {"min_sqft": -1},
        {"listing_type": "for_free"},
        {"proximity_preferences": "x" * 501},
        {"qualitative_preferences": "x" * 501},
        {"preferred_directions": ["W"] * 9},
        {"preferred_directions": ["x" * 21]},
    ],
)
def test_input_has_bounds(ann, change):
    assert _problem(ann.run(**change)) == (422, "invalid")


@pytest.mark.parametrize("number", ["NaN", "Infinity"])
def test_an_amount_is_a_number(ann, number):
    body = f'{{"action": "search", "base_version": 0, "criteria": {{"budget_max": {number}}}}}'
    response = ann.client.post(
        f"/api/searches/{ann.search_id}/runs", content=body, headers={"Idempotency-Key": "k", "Content-Type": "application/json"}
    )
    assert _problem(response) == (422, "invalid")


def test_a_zero_byte_in_what_was_typed_is_dropped(ann, sessions):
    typed = {"qualitative_preferences": "quiet\x00", "proximity_preferences": "a\x00b", "cities": ["Vancouver\x00, BC"]}
    assert ann.run(**typed, preferred_directions=["W\x00"]).status_code == 202
    with sessions() as db:
        criteria = db.scalars(select(Run.criteria)).one()
    assert (criteria["qualitative_preferences"], criteria["proximity_preferences"]) == ("quiet", "ab")
    assert (criteria["cities"], criteria["preferred_directions"]) == (["Vancouver, BC"], ["W"])


def test_a_run_needs_a_key(ann):
    body = {"action": "search", "criteria": CRITERIA, "base_version": 0}
    for headers in ({}, {"Idempotency-Key": ""}, {"Idempotency-Key": "k" * 101}):
        assert _problem(ann.client.post(f"/api/searches/{ann.search_id}/runs", json=body, headers=headers)) == (422, "invalid")
