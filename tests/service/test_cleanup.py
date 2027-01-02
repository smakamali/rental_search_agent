import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier
from unittest.mock import patch

import pytest
from sqlalchemy import func, select, update

from rental_search_agent import proximity
from rental_search_agent.db.models import AuthSession, Run, RunEvent, Search, Summary, UsageEvent, User
from rental_search_agent.db.runs import add_event
from rental_search_agent.db.searches import save_state
from rental_search_agent.db.state_codec import state_to_json
from rental_search_agent.worker.cleanup import clean_up
from rental_search_agent.worker.main import Worker
from rental_search_agent.workflows.state import SearchState
from tests.fixtures.service_data import CRITERIA, searched_state

NOW = datetime(2027, 3, 1, 12, tzinfo=timezone.utc)
DAY, SECOND = timedelta(days=1), timedelta(seconds=1)


@pytest.fixture
def user_id(sessions):
    with sessions.begin() as db:
        user = User(google_sub="1", email="a@x.com")
        db.add(user)
        db.flush()
        return user.id


@pytest.fixture
def searched(sessions, user_id):
    """A search made at NOW, and its id."""

    def make(**change):
        with sessions.begin() as db:
            search = Search(user_id=user_id)
            db.add(search)
            save_state(search, searched_state(), criteria=CRITERIA, needs=None, warnings=[], now=NOW, content_days=30)
            search.active_at = NOW
            for name, value in change.items():
                setattr(search, name, value)
            db.flush()
            return search.id

    return make


def _get(sessions, search_id):
    with sessions() as db:
        return db.get(Search, search_id)


def _add_run(sessions, user_id, search_id, status="succeeded", finished_at=None):
    with sessions.begin() as db:
        run = Run(
            user_id=user_id, search_id=search_id, kind="search", status=status, idempotency_key=str(search_id), criteria={}, finished_at=finished_at
        )
        db.add(run)
        db.flush()
        add_event(db, run.id, "run_finished", {})
        db.add(UsageEvent(user_id=user_id, run_id=run.id, kind="city_search", units=1, created_at=NOW - 400 * DAY))


def _count(sessions, table):
    with sessions() as db:
        return db.scalar(select(func.count()).select_from(table))


def test_nothing_to_do(sessions, searched):
    searched()
    assert clean_up(sessions, NOW + DAY) == {"searches": 0, "events": 0, "sign_ins": 0}


def test_listings_go_after_30_days_and_criteria_stay(sessions, searched):
    search_id = searched(active_at=NOW + 30 * DAY)
    assert clean_up(sessions, NOW + 30 * DAY - SECOND)["searches"] == 0
    assert clean_up(sessions, NOW + 30 * DAY)["searches"] == 1
    search = _get(sessions, search_id)
    assert (search.state, search.expired, search.criteria) == (None, True, CRITERIA)
    assert clean_up(sessions, NOW + 31 * DAY)["searches"] == 0


def test_the_conversation_goes_with_the_homes(sessions, searched, user_id):
    search_id = searched(title="Near work", saved=True, chat_notes=[{"after": 1, "text": "Rent up to $2,500"}])
    with sessions.begin() as db:
        db.add(Summary(search_id=search_id, listing_id="mls-1", fingerprint="1", result={"text": "Bright."}))
    assert clean_up(sessions, NOW + 30 * DAY)["searches"] == 1
    search = _get(sessions, search_id)
    assert (search.state, search.chat_notes, _count(sessions, Summary)) == (None, [], 0)
    assert (search.title, search.saved, search.criteria) == ("Near work", True, CRITERIA)


def test_a_conversation_without_homes_goes_too_and_nothing_expired(sessions, searched):
    talk = SearchState(messages=[{"role": "user", "content": "Hello"}])
    search_id = searched(state=state_to_json(talk), home_count=None)
    assert clean_up(sessions, NOW + 30 * DAY)["searches"] == 1
    search = _get(sessions, search_id)
    assert (search.state, search.expired) == (None, False)


def test_a_message_that_never_got_an_answer_goes_after_30_days(sessions, searched, user_id):
    _add_run(sessions, user_id, searched(content_expires_at=None), status="failed", finished_at=NOW)
    with sessions.begin() as db:
        db.execute(update(Run).values(request={"text": "Near 12 Main St"}))
    clean_up(sessions, NOW + 30 * DAY)
    with sessions() as db:
        assert db.scalar(select(Run.request)) is not None
    clean_up(sessions, NOW + 30 * DAY + SECOND)
    with sessions() as db:
        assert db.scalar(select(Run.request)) is None


def test_trips_go_a_day_after_the_last_visit(sessions, searched):
    search_id = searched()
    assert clean_up(sessions, NOW + DAY + SECOND)["searches"] == 1
    search = _get(sessions, search_id)
    assert "duration_min" not in json.dumps(search.state) and search.needs == "trips"
    assert search.active_at == NOW  # cleaning up is not a visit
    assert clean_up(sessions, NOW + 2 * DAY)["searches"] == 0


@pytest.mark.parametrize("status", ["queued", "running"])
def test_a_search_with_an_active_run_is_left_alone(sessions, searched, user_id, status):
    search_id = searched()
    _add_run(sessions, user_id, search_id, status)
    assert clean_up(sessions, NOW + 31 * DAY)["searches"] == 0
    assert "duration_min" in json.dumps(_get(sessions, search_id).state)


def test_events_go_a_day_after_their_run_ended(sessions, searched, user_id):
    _add_run(sessions, user_id, searched(), finished_at=NOW)
    _add_run(sessions, user_id, searched(), status="running")
    assert clean_up(sessions, NOW + DAY)["events"] == 0
    assert clean_up(sessions, NOW + DAY + SECOND)["events"] == 1
    assert (_count(sessions, RunEvent), _count(sessions, Run), _count(sessions, UsageEvent)) == (1, 2, 2)


def test_expired_sign_ins_go(sessions, user_id):
    with sessions.begin() as db:
        db.add_all(AuthSession(token_hash=bytes([i]), user_id=user_id, expires_at=NOW + i * SECOND) for i in range(3))
    assert clean_up(sessions, NOW + SECOND)["sign_ins"] == 2
    assert _count(sessions, AuthSession) == 1


def test_one_search_that_cannot_be_read_does_not_stop_the_rest(sessions, searched, caplog):
    broken = searched(state={"display_list": [{"proximity": {"a|walk": None}}], "messages": [7]})
    good = [searched(), searched()]
    with sessions.begin() as db:
        db.execute(update(Search).where(Search.id == broken).values(active_at=NOW - DAY))  # first in line
    assert clean_up(sessions, NOW + DAY + SECOND)["searches"] == 2
    assert {_get(sessions, i).needs for i in good} == {"trips"}
    assert str(broken) in caplog.text


def test_two_clean_ups_at_once_do_the_work_once(sessions, searched):
    for _ in range(4):
        searched()
    start = Barrier(2)

    def clean(_):
        start.wait(timeout=10)
        return clean_up(sessions, NOW + DAY + SECOND)["searches"]

    with ThreadPoolExecutor(2) as pool:
        assert sum(pool.map(clean, range(2))) == 4
    searched()
    assert clean_up(sessions, NOW + DAY + SECOND)["searches"] == 1  # the lock was given back


def test_the_worker_cleans_up_when_it_starts(sessions, settings, user_id):
    proximity._DIRECTIONS_CACHE["a", "b", "walking"] = (1.0, 2.0)
    with sessions.begin() as db:
        db.add(AuthSession(token_hash=b"1", user_id=user_id, expires_at=NOW - 900 * DAY))
    worker, done = Worker(settings, sessions), Barrier(2)

    def told(*args):
        result = clean_up(*args)
        done.wait(timeout=10)
        return result

    with patch("rental_search_agent.worker.main.clean_up", side_effect=told):
        worker.start()
        done.wait(timeout=10)
        worker.stop(timeout=10)
    assert _count(sessions, AuthSession) == 0
    assert not proximity._DIRECTIONS_CACHE


def test_travel_times_are_not_kept_for_as_long_as_the_worker_runs():
    proximity._DIRECTIONS_CACHE["a", "b", "walking"] = (1.0, 2.0)
    proximity._PLACES_CACHE[1.0, 2.0] = (1.0, 2.0, "Station")
    proximity.clear_travel_cache()
    assert not proximity._DIRECTIONS_CACHE and not proximity._PLACES_CACHE
