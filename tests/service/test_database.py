import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from rental_search_agent.db.models import AuthSession, Base, Run, RunEvent, Search, UsageEvent, User
from rental_search_agent.db.searches import active_run
from tests.fixtures.databases import checked_test_url


def _user(sessions) -> tuple:
    with sessions.begin() as db:
        user = User(google_sub="sub-1", email="a@x.com")
        db.add(user)
        db.flush()
        search = Search(user_id=user.id)
        db.add(search)
        db.flush()
        return user.id, search.id


def _run(user_id, search_id, status, key, kind="search") -> Run:
    return Run(user_id=user_id, search_id=search_id, kind=kind, status=status, idempotency_key=key, criteria={})


def test_only_a_test_database_is_ever_emptied():
    with pytest.raises(RuntimeError, match="_test"):
        checked_test_url("postgresql+psycopg://homes:homes@localhost:5433/homes")


def test_migration_matches_the_models(engine):
    with engine.connect() as c:
        assert compare_metadata(MigrationContext.configure(c), Base.metadata) == []


@pytest.mark.parametrize("first, allowed", [("queued", False), ("running", False), ("succeeded", True), ("failed", True)])
def test_one_active_run_per_search(sessions, first, allowed):
    user_id, search_id = _user(sessions)
    with sessions.begin() as db:
        db.add(_run(user_id, search_id, first, "one"))
    with sessions() as db:
        db.add(_run(user_id, search_id, "queued", "two"))
        if allowed:
            db.commit()
        else:
            with pytest.raises(IntegrityError):
                db.commit()


def test_writing_a_summary_does_not_keep_a_search_busy(sessions):
    user_id, search_id = _user(sessions)
    with sessions.begin() as db:
        db.add(_run(user_id, search_id, "running", "one", kind="summary"))
        db.flush()
        assert active_run(db, search_id) is None
        db.add(_run(user_id, search_id, "running", "two", kind="summary"))
        db.add(_run(user_id, search_id, "queued", "three", kind="chat"))
    with sessions() as db:
        assert active_run(db, search_id).kind == "chat"


def test_deleting_a_user_keeps_usage_without_them(sessions):
    user_id, search_id = _user(sessions)
    with sessions.begin() as db:
        run = _run(user_id, search_id, "succeeded", "one")
        db.add(run)
        db.flush()
        db.add(RunEvent(run_id=run.id, seq=1, type="run_started", payload={}))
        db.add(AuthSession(token_hash=b"x", user_id=user_id, expires_at=func.now()))
        db.add(UsageEvent(user_id=user_id, run_id=run.id, kind="city_search", units=3))
    with sessions.begin() as db:
        db.delete(db.get(User, user_id))
    with sessions() as db:
        for table in (Search, Run, RunEvent, AuthSession):
            assert db.scalar(select(func.count()).select_from(table)) == 0, table
        usage = db.scalars(select(UsageEvent)).one()
        assert (usage.user_id, usage.run_id, usage.units) == (None, None, 3)
