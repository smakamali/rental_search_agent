from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from rental_search_agent.admin import main
from rental_search_agent.db.limits import day_start, is_paused
from rental_search_agent.db.models import Invite, Preferences, UsageEvent, User
from rental_search_agent.preference_store import SqlitePreferenceStore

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
        db.add_all(UsageEvent(user_id=user.id, kind=kind, units=n) for kind, n in [("city_search", 5), ("city_search", 2), ("ranking", 1), ("chat_message", 31)])
        db.add(UsageEvent(user_id=user.id, kind="ranking", units=50, created_at=datetime(2020, 1, 1, tzinfo=UTC)))
    assert admin("usage") == 0
    out = capsys.readouterr().out
    assert "7" in out and "31" in out and "a@x.com" in out and "50" not in out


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


# --- Bringing over what Streamlit saved -----------------------------------

OLD = {"location": "Metro Vancouver; Victoria, BC", "listing_type": "for_sale", "budget_max": "900000", "min_bedrooms": "2",
       "min_sqft": "a lot", "require_den": "true", "preferred_directions": "S, W", "qualitative_preferences": "quiet"}


@pytest.fixture
def old_file(tmp_path):
    def write(**people):
        store = SqlitePreferenceStore(tmp_path / "preferences.db")
        for sub, (email, prefs) in people.items():
            store.upsert_user(sub, email=email, name="Ann")
            store.save(sub, prefs)
        return str(tmp_path / "preferences.db")

    return write


def _preferences(sessions):
    with sessions() as db:
        rows = db.execute(select(User.google_sub, User.email, Preferences.defaults, Preferences.budgets).join(Preferences))
        return {sub: (email, defaults, budgets) for sub, email, defaults, budgets in rows}


def test_importing_preferences(admin, sessions, old_file, capsys):
    path = old_file(s1=("Ann@x.com", OLD), s2=("b@x.com", {}), s3=("", OLD))
    assert admin("import-preferences", path) == 0
    assert capsys.readouterr().out.strip() == "1 imported."
    (email, defaults, budgets) = _preferences(sessions).pop("s1")
    assert (email, budgets) == ("ann@x.com", {"for_sale": 900000})
    assert (defaults["listing_type"], defaults["min_bedrooms"], defaults["min_sqft"]) == ("for_sale", 2, None)
    assert (defaults["require_den"], defaults["preferred_directions"], defaults["qualitative_preferences"]) == (True, ["S", "W"], "quiet")
    assert {"Vancouver, BC", "Victoria, BC"} <= set(defaults["cities"]) and "budget_max" not in defaults
    before = _preferences(sessions)
    assert admin("import-preferences", path) == 0
    assert capsys.readouterr().out.strip() == "0 imported." and _preferences(sessions) == before


def test_importing_finds_the_person_by_their_google_account_and_keeps_their_defaults(admin, sessions, old_file):
    with sessions.begin() as db:
        here, chose = User(google_sub="s1", email="new@x.com"), User(google_sub="s2", email="b@x.com")
        db.add_all([here, chose])
        db.flush()
        db.add(Preferences(user_id=chose.id, defaults=None, budgets={"for_rent": 2000}, view="map"))
    admin("import-preferences", old_file(s1=("old@x.com", OLD), s2=("b@x.com", OLD)))
    found = _preferences(sessions)
    assert (found["s1"][0], found["s1"][1]["min_bedrooms"]) == ("new@x.com", 2)
    assert found["s2"][1:] == (None, {"for_rent": 2000})


def test_a_look_alone_does_not_stop_the_import(admin, sessions, old_file):
    with sessions.begin() as db:
        user = User(google_sub="s1", email="a@x.com")
        db.add(user)
        db.flush()
        db.add(Preferences(user_id=user.id, budgets={}, view="map"))
    admin("import-preferences", old_file(s1=("a@x.com", OLD)))
    assert _preferences(sessions)["s1"][1]["min_bedrooms"] == 2


@pytest.mark.parametrize("content", [None, b"", b"not a database"])
def test_importing_from_something_else(admin, sessions, tmp_path, content, capsys):
    path = tmp_path / "other.db"
    if content is not None:
        path.write_bytes(content)
    assert admin("import-preferences", str(path)) == 2
    assert "preferences" in capsys.readouterr().err and path.exists() is (content is not None)
