"""Service tests run against a real Postgres, in a database of their own that is emptied for each test."""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError

from rental_search_agent.api.app import create_app
from rental_search_agent.db.engine import make_engine, make_sessions, migrate
from rental_search_agent.db.models import Base, Invite
from rental_search_agent.service_settings import ServiceSettings

DEFAULT_URL = "postgresql+psycopg://homes:homes@localhost:5433/homes_test"
START = "Start Postgres: docker compose -f deploy/compose.yaml up -d --wait"


def checked_test_url(raw: str) -> str:
    """Every table is emptied, so never touch a database that is not for tests."""
    name = make_url(raw).database or ""
    if not name.endswith("_test"):
        raise RuntimeError(f"Tests only use a database whose name ends in _test, not {name!r}.")
    return raw


TEST_URL = checked_test_url(os.environ.get("TEST_DATABASE_URL") or DEFAULT_URL)


def _create_if_missing(raw: str) -> None:
    url = make_url(raw)
    admin = create_engine(
        url.set(database="postgres"), isolation_level="AUTOCOMMIT", connect_args={"connect_timeout": 3}
    )
    try:
        with admin.connect() as c:
            if not c.scalar(text("select 1 from pg_database where datname = :n"), {"n": url.database}):
                c.execute(text(f'create database "{url.database}"'))
    finally:
        admin.dispose()


@pytest.fixture(scope="session")
def settings() -> ServiceSettings:
    return ServiceSettings.from_env(
        {
            "APP_ENV": "local",
            "DATABASE_URL": TEST_URL,
            "PUBLIC_ORIGIN": "http://localhost:3100",
            "SESSION_SECRET": "test-only-" * 4,
            "DEV_SIGN_IN": "true",
        }
    )


@pytest.fixture(scope="session")
def _migrated(settings):
    try:
        _create_if_missing(TEST_URL)
    except OperationalError:
        if os.environ.get("CI"):
            raise
        pytest.skip(START)
    migrate(TEST_URL)
    engine = make_engine(settings)
    yield engine
    engine.dispose()


@pytest.fixture
def engine(_migrated):
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with _migrated.begin() as c:
        c.execute(text(f"truncate {tables} cascade"))
    return _migrated


@pytest.fixture
def sessions(engine):
    return make_sessions(engine)


@pytest.fixture
def invite(sessions):
    """Adds or changes an invite: ``invite("a@x.com")``, ``invite("@x.com", "revoked")``."""

    def add(entry: str, status: str = "active") -> None:
        kind, value = ("domain", entry[1:]) if entry.startswith("@") else ("email", entry)
        with sessions.begin() as db:
            row = db.scalar(select(Invite).filter_by(kind=kind, value=value))
            if row:
                row.status = status
            else:
                db.add(Invite(kind=kind, value=value, status=status))

    return add


@pytest.fixture
def app(settings, engine):
    return create_app(settings, engine)


@pytest.fixture
def client_for(app, settings, invite):
    """A browser signed in as someone."""

    def sign_in(email: str, invited: bool = True) -> TestClient:
        if invited:
            invite(email)
        client = TestClient(app, headers={"Origin": settings.public_origin})
        assert client.post("/api/auth/dev", json={"email": email}).status_code == 204
        return client

    return sign_in


@pytest.fixture
def ann(client_for, sessions):
    """Someone at their screen, with one empty search open."""
    from tests.service.person import Person

    return Person(client_for("a@x.com"), sessions)
