from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from rental_search_agent.admin import main
from rental_search_agent.db.limits import day_start, is_paused
from rental_search_agent.db.models import Invite, UsageEvent, User

UTC = timezone.utc


@pytest.fixture
def admin(sessions):
    return lambda *args: main(list(args), sessions=sessions)


def _invites(sessions):
    with sessions() as db:
        return {(i.kind, i.value): i.status for i in db.scalars(select(Invite))}


def test_inviting(admin, sessions, invite, capsys):
    invite("asked@x.com", "requested")
    assert admin("invite", "list", "--requested") == 0
    assert "asked@x.com" in capsys.readouterr().out
    for entry in ("Asked@x.com", "@Friends.com", "asked@x.com"):
        assert admin("invite", "add", entry) == 0
    assert _invites(sessions) == {("email", "asked@x.com"): "active", ("domain", "friends.com"): "active"}
    assert admin("invite", "revoke", "asked@x.com") == 0
    assert _invites(sessions)["email", "asked@x.com"] == "revoked"


def test_revoking_someone_who_came_in_through_their_domain(admin, sessions, invite):
    invite("@x.com")
    assert admin("invite", "revoke", "a@x.com") == 0
    assert _invites(sessions)["email", "a@x.com"] == "revoked"


@pytest.mark.parametrize("entry", ["friends", "a@", "@", "a b@x.com", "x.com", "a@@x.com"])
def test_refuses_what_is_neither_an_email_nor_a_domain(admin, sessions, entry, capsys):
    assert admin("invite", "add", entry) == 2
    assert "email" in capsys.readouterr().err
    assert _invites(sessions) == {}


def test_importing_the_old_list_twice_changes_nothing(admin, sessions, invite, monkeypatch):
    monkeypatch.setenv("AUTH_ALLOWLIST", "a@x.com, @y.com, z.com")
    invite("a@x.com", "revoked")
    for _ in range(2):
        assert admin("invite", "import-allowlist") == 0
    assert _invites(sessions) == {
        ("email", "a@x.com"): "revoked", ("domain", "y.com"): "active", ("domain", "z.com"): "active",
    }


def test_pausing(admin, sessions):
    with sessions() as db:
        assert is_paused(db) is False
    for command, paused in (("pause", True), ("pause", True), ("resume", False)):
        assert admin(command) == 0
        with sessions() as db:
            assert is_paused(db) is paused


def test_usage(admin, sessions, capsys):
    with sessions.begin() as db:
        user = User(google_sub="1", email="a@x.com")
        db.add(user)
        db.flush()
        db.add_all(UsageEvent(user_id=user.id, kind=kind, units=n) for kind, n in [("city_search", 5), ("city_search", 2), ("ranking", 1)])
        db.add(UsageEvent(user_id=user.id, kind="ranking", units=50, created_at=datetime(2020, 1, 1, tzinfo=UTC)))
    assert admin("usage") == 0
    out = capsys.readouterr().out
    assert "7" in out and "a@x.com" in out and "50" not in out


@pytest.mark.parametrize(
    "now, start",
    [
        (datetime(2027, 7, 2, 6, 59, tzinfo=UTC), datetime(2027, 7, 1, 7, tzinfo=UTC)),  # summer time
        (datetime(2027, 7, 2, 7, 0, tzinfo=UTC), datetime(2027, 7, 2, 7, tzinfo=UTC)),
        (datetime(2026, 1, 2, 7, 59, tzinfo=UTC), datetime(2026, 1, 1, 8, tzinfo=UTC)),  # winter, before BC kept summer time
        (datetime(2027, 1, 2, 7, 0, tzinfo=UTC), datetime(2027, 1, 2, 7, tzinfo=UTC)),
    ],
)
def test_the_day_starts_at_midnight_in_vancouver(now, start):
    assert day_start(now) == start
