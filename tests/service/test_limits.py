from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from threading import Barrier

import pytest
from sqlalchemy import func, select

from rental_search_agent.db.limits import LimitReached, Use, refund, reserve, usage_today
from rental_search_agent.db.models import Run, Search, UsageEvent, User

NOW = datetime(2027, 7, 2, 20, tzinfo=timezone.utc)


@pytest.fixture
def person(sessions):
    """Someone with a run to charge, as (user id, run id)."""

    def make(name="a"):
        with sessions.begin() as db:
            user = User(google_sub=name, email=f"{name}@x.com")
            db.add(user)
            db.flush()
            search = Search(user_id=user.id)
            db.add(search)
            db.flush()
            run = Run(user_id=user.id, search_id=search.id, kind="search", idempotency_key=name, criteria={})
            db.add(run)
            db.flush()
            return user.id, run.id

    return make


def _charge(sessions, settings, person, units, kind="city_search", now=NOW):
    with sessions.begin() as db:
        reserve(db, settings=settings, user_id=person[0], kind=kind, units=units, run_id=person[1], now=now)


def _used(sessions):
    with sessions() as db:
        return db.scalar(select(func.coalesce(func.sum(UsageEvent.units), 0)))


def test_parallel_requests_cannot_slip_past(sessions, settings, person):
    limited, someone, start = replace(settings, city_searches_user=5), person(), Barrier(10)

    def ask(_):
        start.wait(timeout=10)
        try:
            _charge(sessions, limited, someone, 1)
            return "ok"
        except LimitReached:
            return "limit"

    with ThreadPoolExecutor(10) as pool:
        outcomes = list(pool.map(ask, range(10)))
    assert outcomes.count("ok") == 5 and _used(sessions) == 5


def test_five_cities_use_five(sessions, settings, person):
    someone = person()
    _charge(sessions, settings, someone, 28)
    with pytest.raises(LimitReached) as error:
        _charge(sessions, settings, someone, 5)
    assert (error.value.scope, error.value.needed, error.value.left) == ("user", 5, 2)
    assert _used(sessions) == 28
    _charge(sessions, settings, someone, 2)


def test_the_whole_app_has_a_limit(sessions, settings, person):
    limited = replace(settings, city_searches_app=10)
    _charge(sessions, limited, person("a"), 8)
    with pytest.raises(LimitReached) as error:
        _charge(sessions, limited, person("b"), 3)
    assert (error.value.scope, error.value.needed, error.value.left) == ("app", 3, 2)


def test_ranking_has_its_own_limits(sessions, settings, person):
    limited, someone = replace(settings, rankings_user=1, city_searches_user=1), person()
    _charge(sessions, limited, someone, 1)
    _charge(sessions, limited, someone, 1, kind="ranking")
    with pytest.raises(LimitReached):
        _charge(sessions, limited, someone, 1, kind="ranking")


def test_a_new_day_starts_again(sessions, settings, person):
    someone = person()
    _charge(sessions, settings, someone, 30)
    _charge(sessions, settings, someone, 30, now=NOW + timedelta(days=1))


def test_a_refund_gives_the_units_back(sessions, settings, person):
    one, other = person("a"), person("b")
    _charge(sessions, settings, one, 30)
    _charge(sessions, settings, other, 4)
    with sessions.begin() as db:
        refund(db, one[1])
    assert _used(sessions) == 4
    _charge(sessions, settings, one, 30)


@pytest.mark.parametrize(
    "kind, setting", [("chat_message", "chat_messages"), ("summary", "summaries"), ("route", "routes")]
)
def test_each_kind_has_its_own_limit(sessions, settings, person, kind, setting):
    someone = person()
    limited = replace(settings, **{f"{setting}_user": 2})
    _charge(sessions, limited, someone, 9)  # city searches do not count
    _charge(sessions, limited, someone, 2, kind=kind)
    with pytest.raises(LimitReached) as refused:
        _charge(sessions, limited, someone, 1, kind=kind)
    assert (refused.value.scope, refused.value.left) == ("user", 0)
    with pytest.raises(LimitReached) as refused:
        _charge(sessions, replace(settings, **{f"{setting}_app": 2}), person("b"), 1, kind=kind)
    assert refused.value.scope == "app"


def test_todays_use_is_ones_own_and_starts_at_midnight(sessions, settings, person):
    someone, other = person(), person("b")
    _charge(sessions, settings, someone, 3)
    _charge(sessions, settings, someone, 1, kind="summary")
    _charge(sessions, settings, someone, 5, now=NOW - timedelta(days=1))
    _charge(sessions, settings, other, 7)
    with sessions() as db:
        used = usage_today(db, settings, someone[0], NOW)
    assert used == [
        Use("city_search", 3, 30),
        Use("ranking", 0, 100),
        Use("chat_message", 0, 100),
        Use("summary", 1, 30),
        Use("route", 0, 100),
    ]
