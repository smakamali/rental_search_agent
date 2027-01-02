"""Databases that tests may create and empty."""

from __future__ import annotations

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


def checked_test_url(raw: str) -> str:
    """Every table is emptied, so never touch a database that is not for tests."""
    name = make_url(raw).database or ""
    if not name.endswith("_test"):
        raise RuntimeError(f"Tests only use a database whose name ends in _test, not {name!r}.")
    return raw


def create_if_missing(raw: str, *, fresh: bool = False) -> None:
    """``fresh`` starts a test database over."""
    url = make_url(raw)
    admin = create_engine(
        url.set(database="postgres"), isolation_level="AUTOCOMMIT", connect_args={"connect_timeout": 3}
    )
    try:
        with admin.connect() as c:
            if fresh:
                checked_test_url(raw)
                c.execute(text(f'drop database if exists "{url.database}" with (force)'))
            if not c.scalar(text("select 1 from pg_database where datname = :n"), {"n": url.database}):
                c.execute(text(f'create database "{url.database}"'))
    finally:
        admin.dispose()
