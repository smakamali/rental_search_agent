import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier
from unittest.mock import patch
from uuid import UUID

import pytest
from sqlalchemy import select, text, update
from sqlalchemy.exc import OperationalError, StatementError

from rental_search_agent.backends.errors import SearchBackendError
from rental_search_agent.db.limits import set_paused
from rental_search_agent.db.models import Run, RunEvent, Search, UsageEvent
from rental_search_agent.db.runs import claim, recover, renew
from rental_search_agent.worker.main import Worker
from rental_search_agent.worker.runner import execute
from tests.fixtures.sample_providers import sample_providers
from tests.service.person import Person

UNRANKED = "These homes are not ranked yet. Choose Update ranking."


@pytest.fixture(autouse=True)
def source():
    with sample_providers() as backend:
        yield backend


@pytest.fixture
def worker(settings, sessions):
    return Worker(settings, sessions)


class Result:
    """What a run left behind."""

    def __init__(self, person, sessions, run_id):
        with sessions() as db:
            self.run = db.get(Run, UUID(run_id))
            self.search = db.get(Search, UUID(person.search_id))
            rows = db.scalars(select(RunEvent).filter_by(run_id=self.run.id).order_by(RunEvent.seq)).all()
            self.units = db.scalar(select(UsageEvent.units).filter_by(run_id=self.run.id))
        self.events = [e.payload.get("stage", e.type) for e in rows]
        self.last = (rows[-1].type, rows[-1].payload) if rows else None
        self.ends = [e for e in rows if e.type in ("run_finished", "run_failed")]
        self.view = person.client.get(f"/api/searches/{person.search_id}").json()
        self.homes = self.view["homes"]


@pytest.fixture
def go(ann, worker, sessions):
    """Press the button, let the worker do it, and look at what is left."""

    def run(action="search", **criteria):
        response = ann.run(action, **criteria)
        assert response.status_code == 202, response.text
        assert worker.run_one() is True
        return Result(ann, sessions, response.json()["run_id"])

    return run


def _claimed(ann, sessions, action="search", **criteria):
    run_id = ann.run(action, **criteria).json()["run_id"]
    with sessions.begin() as db:
        assert str(claim(db, "w1", datetime.now(timezone.utc)).id) == run_id
    return run_id


# --- What a run leaves behind ---------------------------------------------


def test_a_search_finds_ranks_and_saves(go, worker):
    done = go()
    assert done.events == ["run_started", "prepare", "search", "commute", "limits", "rank", "run_finished"]
    assert (done.run.status, done.run.error_code) == ("succeeded", None) and done.run.finished_at
    assert done.search.version > 0 and done.search.needs is None
    assert done.search.home_count == len(done.homes) > 2
    assert [h["rank"] for h in done.homes] == list(range(1, len(done.homes) + 1))
    assert all(h["match_pct"] is not None for h in done.homes)
    assert (done.view["warnings"], done.view["active_run"], done.units) == ([], None, 1)
    days = done.search.content_expires_at - datetime.now(timezone.utc)
    assert timedelta(days=29, hours=23) < days <= timedelta(days=30)
    assert worker.run_one() is False


def test_rent_then_buy(go):
    assert {h["listing_type"] for h in go().homes} == {"for_rent"}
    bought = go(listing_type="for_sale", budget_max=1_000_000)
    assert {h["listing_type"] for h in bought.homes} == {"for_sale"}
    assert bought.view["criteria"]["listing_type"] == "for_sale"


def test_a_search_that_finds_nothing(go):
    done = go(cities=["Anmore, BC"])
    assert (done.run.status, done.homes, done.view["warnings"], done.search.needs) == ("succeeded", [], [], None)


def test_a_rerank_does_not_call_the_source(go, source):
    first = go()
    again = go("rerank", qualitative_preferences="balcony")
    assert len(source.calls) == 1
    assert again.events == ["run_started", "prepare", "commute", "limits", "rank", "run_finished"]
    assert again.view["criteria"]["qualitative_preferences"] == "balcony"
    assert again.homes[0]["score_breakdown"]["components"]["semantic"] is not None
    assert again.search.content_expires_at == first.search.content_expires_at


def test_a_source_failure_keeps_earlier_homes(go, source):
    before = go()
    after = go(cities=["Bowen Island, BC"])
    assert (after.run.status, after.last) == ("failed", ("run_failed", {"code": "source_unavailable"}))
    assert (after.search.version, after.homes, after.view["criteria"]) == (before.search.version, before.homes, before.view["criteria"])
    assert after.units == 1
    assert "internal detail" not in json.dumps(after.view)


def test_a_missed_city_is_named(go):
    done = go(cities=["Vancouver, BC", "Bowen Island, BC"])
    assert done.view["warnings"] == ["Bowen Island could not be searched. Showing Vancouver only."]
    assert go("rerank", cities=["Vancouver, BC", "Bowen Island, BC"]).view["warnings"] == done.view["warnings"]


def test_a_place_that_cannot_be_found_is_named(go):
    done = go(proximity_preferences="40 min by transit to Hogwarts")
    assert done.view["warnings"] == ["We could not work out trips to Hogwarts. Check the spelling or add the city."]


@pytest.mark.parametrize(
    "broken, warning",
    [
        ("preference_apply.parse_proximity_preferences", "We could not work out trip times, so they were not used in this ranking."),
        ("preference_apply.score_listings_by_preferences", "We could not score these homes, so they are in the order the source gave them."),
        ("match_scoring.embed_texts", "We could not compare these homes with your own words, so they were not used in this ranking."),
    ],
)
def test_a_step_that_failed_is_named_and_can_be_tried_again(go, source, broken, warning):
    wanted = {"proximity_preferences": "40 min by transit to Waterfront Station", "qualitative_preferences": "balcony"}
    with patch(f"rental_search_agent.{broken}", side_effect=RuntimeError("provider detail")):
        done = go(**wanted)
    assert (done.run.status, done.view["warnings"], done.view["needs"]) == ("succeeded", [warning], "ranking")
    assert done.view["can_rerank"] is True
    again = go("rerank", **wanted)
    assert (again.view["warnings"], again.view["needs"], len(source.calls)) == ([], None, 1)


def test_signed_in_runs_leave_the_local_preferences_alone(go, tmp_path, monkeypatch):
    monkeypatch.setenv("PREFS_DB_PATH", str(tmp_path / "preferences.db"))
    with patch("rental_search_agent.preference_store.default_preferences_file_path", return_value=tmp_path / "p.json"):
        go()
        go("rerank")
    assert list(tmp_path.iterdir()) == []


# --- Interrupted ----------------------------------------------------------


def test_homes_survive_a_crash_while_ranking(ann, go, worker, sessions, source):
    with patch("rental_search_agent.preference_apply.score_listings_by_preferences", side_effect=SystemExit):
        run_id = ann.run().json()["run_id"]
        with pytest.raises(SystemExit):
            worker.run_one()
    with sessions.begin() as db:
        assert recover(db, datetime.now(timezone.utc) + timedelta(seconds=61)) == 1
    left = Result(ann, sessions, run_id)
    assert left.last == ("run_failed", {"code": "worker_lost"})
    assert (left.search.needs, left.view["warnings"], left.view["can_rerank"]) == ("ranking", [UNRANKED], True)
    assert len(left.homes) > 2 and left.homes[0]["match_pct"] is None
    done = go("rerank")
    assert (len(source.calls), done.search.needs, done.view["warnings"]) == (1, None, [])
    assert done.homes[0]["match_pct"] is not None


def test_an_unexpected_error_is_plain_and_logged_with_the_run(ann, worker, sessions, caplog):
    with patch("rental_search_agent.worker.runner.run_preference_search", side_effect=RuntimeError("secret detail")):
        run_id = ann.run().json()["run_id"]
        worker.run_one()
    left = Result(ann, sessions, run_id)
    assert left.last == ("run_failed", {"code": "internal"}) and left.units == 0
    assert run_id in caplog.text and "RuntimeError" in caplog.text


def test_a_worker_that_lost_its_lease_changes_nothing(ann, sessions, settings, source):
    """The laptop slept during the fetch, and the run was given up before it woke."""
    run_id = _claimed(ann, sessions)
    fetch = source.search

    def slow(filters):
        with sessions.begin() as db:
            recover(db, datetime.now(timezone.utc) + timedelta(hours=1))
        return fetch(filters)

    source.search = slow
    execute(UUID(run_id), worker="w1", sessions=sessions, settings=settings)
    left = Result(ann, sessions, run_id)
    assert (left.search.version, left.homes, len(left.ends)) == (0, None, 1)
    assert left.last == ("run_failed", {"code": "worker_lost"})


def test_a_search_deleted_during_its_run_is_not_an_error(ann, sessions, settings, source, caplog):
    run_id = _claimed(ann, sessions)
    fetch = source.search

    def slow(filters):
        with sessions.begin() as db:
            db.delete(db.get(Search, UUID(ann.search_id)))
        return fetch(filters)

    source.search = slow
    execute(UUID(run_id), worker="w1", sessions=sessions, settings=settings)
    assert not [r for r in caplog.records if r.levelname == "ERROR"]


# --- The queue ------------------------------------------------------------


def test_two_workers_never_take_the_same_run(ann, client_for, sessions):
    people = [ann] + [Person(client_for(f"p{i}@x.com"), sessions) for i in range(4)]
    queued = {p.run().json()["run_id"] for p in people}
    start = Barrier(8)

    def take(i):
        start.wait(timeout=10)
        with sessions.begin() as db:
            run = claim(db, f"w{i}", datetime.now(timezone.utc))
            time.sleep(0.05)
            return run and str(run.id)

    with ThreadPoolExecutor(8) as pool:
        taken = [run_id for run_id in pool.map(take, range(8)) if run_id]
    assert len(taken) == len(set(taken)) and set(taken) <= queued
    assert len(taken) == 5


def test_a_dead_worker_fails_the_run_and_does_not_replay_it(ann, worker, sessions):
    run_id = _claimed(ann, sessions)
    now = datetime.now(timezone.utc)
    with sessions.begin() as db:
        assert recover(db, now + timedelta(seconds=55)) == 0
        renew(db, "w1", [UUID(run_id)], now + timedelta(seconds=55))
        renew(db, "another", [UUID(run_id)], now + timedelta(hours=9))
        assert recover(db, now + timedelta(seconds=100)) == 0
        assert recover(db, now + timedelta(seconds=120)) == 1
    left = Result(ann, sessions, run_id)
    assert (left.run.status, left.last, left.units) == ("failed", ("run_failed", {"code": "worker_lost"}), 0)
    assert worker.run_one() is False


@pytest.mark.parametrize("action", ["search", "rerank"])
def test_a_run_nobody_starts_is_refunded(ann, sessions, action):
    if action == "rerank":
        ann.found_homes()
    run_id = ann.run(action).json()["run_id"]
    now = datetime.now(timezone.utc)
    with sessions.begin() as db:
        assert recover(db, now + timedelta(seconds=110)) == 0
        assert recover(db, now + timedelta(seconds=125)) == 1
    left = Result(ann, sessions, run_id)
    assert (left.run.status, left.last, left.units) == ("failed", ("run_failed", {"code": "not_started"}), 0)


# --- Cancelled or paused --------------------------------------------------


def _ask_to_cancel(sessions):
    with sessions.begin() as db:
        db.execute(update(Run).values(cancel_requested=True))


@pytest.mark.parametrize("action", ["search", "rerank"])
def test_cancel_before_anything_is_spent(ann, sessions, settings, source, action):
    if action == "rerank":
        ann.found_homes()
    run_id = _claimed(ann, sessions, action)
    _ask_to_cancel(sessions)
    execute(UUID(run_id), worker="w1", sessions=sessions, settings=settings)
    left = Result(ann, sessions, run_id)
    assert (left.run.status, left.last, source.calls) == ("cancelled", ("run_failed", {"code": "cancelled"}), [])
    if action == "search":
        assert left.units == 0


def test_cancel_during_the_fetch_keeps_the_homes(ann, sessions, settings, source):
    run_id = _claimed(ann, sessions)
    fetch = source.search

    def cancelled_meanwhile(filters):
        _ask_to_cancel(sessions)
        return fetch(filters)

    source.search = cancelled_meanwhile
    execute(UUID(run_id), worker="w1", sessions=sessions, settings=settings)
    left = Result(ann, sessions, run_id)
    assert (left.run.status, left.last) == ("cancelled", ("run_failed", {"code": "cancelled"}))
    assert len(left.homes) > 2 and left.search.needs == "ranking" and left.units == 1
    assert "rank" not in left.events


@pytest.mark.parametrize("action", ["search", "rerank"])
def test_pausing_stops_a_queued_run_before_it_spends(ann, sessions, settings, source, action):
    if action == "rerank":
        ann.found_homes()
    run_id = _claimed(ann, sessions, action)
    with sessions.begin() as db:
        set_paused(db, True)
    execute(UUID(run_id), worker="w1", sessions=sessions, settings=settings)
    left = Result(ann, sessions, run_id)
    assert (left.run.status, left.last, source.calls) == ("failed", ("run_failed", {"code": "paused"}), [])
    if action == "search":
        assert left.units == 0


# --- The database ---------------------------------------------------------


def test_no_transaction_is_open_during_the_fetch(go, sessions, source):
    fetch, seen = source.search, []

    def look(filters):
        with sessions() as db:
            query = "select count(*) from pg_stat_activity where datname = current_database() and state like 'idle in transaction%'"
            seen.append(db.scalar(text(query)))
        return fetch(filters)

    source.search = look
    go()
    assert seen == [0]


def test_database_errors_do_not_repeat_what_was_stored(sessions):
    with sessions() as db, pytest.raises(StatementError) as error:
        db.execute(text("select 1 / length(:home) - 1 / (length(:home) - 21)"), {"home": "742 Evergreen Terrace"})
    assert "division by zero" in str(error.value) and "Evergreen" not in str(error.value)


def _until(condition, seconds=15):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.05)
    return False


def test_a_started_worker_does_what_is_queued_and_stops(ann, worker, sessions):
    worker.start()
    try:
        run_id = ann.run().json()["run_id"]
        with sessions() as db:
            assert _until(lambda: db.scalar(select(Run.status).filter_by(id=UUID(run_id))) == "succeeded" or db.rollback())
    finally:
        assert worker.stop(timeout=10) is True
    ann.run("rerank")
    time.sleep(0.8)
    assert worker.run_one() is True  # nobody had taken it


def test_a_lost_database_connection_does_not_end_the_worker(ann, worker, sessions, caplog):
    real, failures = worker.run_one, [OperationalError("select 1", {}, Exception("connection lost"))] * 2

    def flaky():
        if failures:
            raise failures.pop()
        return real()

    worker.run_one, worker.retry_after = flaky, 0.05
    ann.run()
    worker.start()
    try:
        with sessions() as db:
            assert _until(lambda: db.scalar(select(Run.status)) == "succeeded" or db.rollback())
    finally:
        worker.stop(timeout=10)
    assert "OperationalError" in caplog.text


def test_a_run_whose_end_could_not_be_written_is_given_up(ann, worker, sessions):
    """The worker is alive, so its name alone must not keep an abandoned run going."""
    run_id = ann.run().json()["run_id"]
    lost = OperationalError("", {}, Exception("connection"))
    with patch("rental_search_agent.db.runs._end", side_effect=lost), pytest.raises(OperationalError):
        worker.run_one()
    with sessions.begin() as db:
        db.execute(update(Run).values(lease_until=datetime.now(timezone.utc) - timedelta(seconds=1)))
    worker._beat()
    done = Result(ann, sessions, run_id)
    assert (done.run.status, done.run.error_code) == ("failed", "worker_lost")
    assert ann.run(budget_max=2500).status_code == 202


def test_a_run_under_way_keeps_its_lease(ann, worker, sessions, source):
    run_id, fetch = ann.run().json()["run_id"], source.search

    def long(filters):
        with sessions.begin() as db:
            db.execute(update(Run).values(lease_until=datetime.now(timezone.utc) + timedelta(seconds=5)))
        worker._beat()
        return fetch(filters)

    with patch.object(source, "search", side_effect=long):
        worker.run_one()
    assert Result(ann, sessions, run_id).run.status == "succeeded"


# --- What was asked for ---------------------------------------------------


def test_what_was_typed_is_kept_while_a_first_search_runs_and_after_it_fails(ann, go, sessions, source):
    asked = {"cities": ["Burnaby, BC"], "budget_max": 2345.0, "proximity_preferences": "20 min walk to Main St"}
    ann.run(**asked)
    view = ann.client.get(f"/api/searches/{ann.search_id}").json()
    assert {k: view["asked"][k] for k in asked} == asked and view["criteria"]["cities"] == []
    ann.finish_runs()
    with patch.object(source, "search", side_effect=RuntimeError("down")):
        view = go(**asked).view
    assert {k: view["asked"][k] for k in asked} == asked and view["homes"] is None
    assert ann.client.get("/api/searches").json()[0]["criteria"]["cities"] == ["Burnaby, BC"]
    assert ann.client.post("/api/searches").json()["id"] != ann.search_id  # a new search starts empty


def test_nothing_else_was_asked_for_once_the_homes_answer_it(go, source):
    assert go().view["asked"] is None
    with patch.object(source, "search", side_effect=RuntimeError("down")):
        assert go(budget_max=2000).view["asked"]["budget_max"] == 2000
    done = go("rerank", qualitative_preferences="quiet")
    assert done.view["asked"] is None and done.view["criteria"]["qualitative_preferences"] == "quiet"


def test_searching_again_gets_new_homes_and_keeps_what_the_assistant_narrowed(go, source, sessions):
    first = go()
    with sessions.begin() as db:  # as if the assistant had searched from $1,000 up
        search = db.get(Search, first.search.id)
        search.state = json.loads(json.dumps(search.state).replace('\\"price_max\\"', '\\"price_min\\": 1000, \\"price_max\\"'))
    asked = len(source.calls)
    done = go(fresh=True)
    assert len(source.calls) == asked + 1 and source.calls[-1].price_min == 1000
    assert done.view["searched_at"] > first.view["searched_at"]


def test_searching_again_when_the_source_is_down_keeps_the_homes(go, source):
    before = go()
    with patch.object(source, "search", side_effect=SearchBackendError("down")):
        done = go(fresh=True)
    assert done.last == ("run_failed", {"code": "source_unavailable"}) and done.homes == before.homes
