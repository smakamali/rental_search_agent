"""What belongs to the person and not to one search."""

from datetime import datetime, timezone

import pytest
from sqlalchemy import func, select

from rental_search_agent.db.limits import LIMITS, reserve
from rental_search_agent.db.models import Invite, Run, Search, UsageEvent, User
from tests.fixtures.service_data import CRITERIA

DEFAULTS = "/api/account/defaults"


@pytest.fixture
def me(ann):
    return ann.client


def _new_search(client):
    return client.get(f"/api/searches/{client.post('/api/searches').json()['id']}").json()


def test_a_new_account(me, settings):
    assert me.get("/api/account").json() == {
        "email": "a@x.com",
        "name": "",
        "defaults": None,
        "usage": [{"kind": kind, "used": 0, "limit": getattr(settings, f"{name}_user")} for kind, name in LIMITS.items()],
    }
    assert (_new_search(me)["defaults"], _new_search(me)["budgets"]) == (None, {"for_rent": None, "for_sale": None})


def test_what_was_used_today(ann, me):
    ann.run(cities=["Vancouver, BC", "Burnaby, BC"])
    assert me.get("/api/account").json()["usage"][0]["used"] == 2


def test_defaults(me, client_for):
    assert me.put(DEFAULTS, json=CRITERIA).status_code == 204
    assert me.get("/api/account").json()["defaults"] == CRITERIA
    assert _new_search(me)["defaults"] == CRITERIA
    assert _new_search(client_for("b@x.com"))["defaults"] is None


def test_the_budgets_for_renting_and_buying_are_apart(me):
    buying = {**CRITERIA, "listing_type": "for_sale", "budget_max": 900_000}
    for criteria in (CRITERIA, buying):
        me.put(DEFAULTS, json=criteria)
    view = _new_search(me)
    assert (view["defaults"], view["budgets"]) == (buying, {"for_rent": 2900, "for_sale": 900_000})
    me.put(DEFAULTS, json={**CRITERIA, "budget_max": None})
    assert _new_search(me)["budgets"] == {"for_rent": None, "for_sale": 900_000}


def test_clearing_the_defaults_keeps_the_look(me, client_for):
    me.put(DEFAULTS, json=CRITERIA)
    me.patch("/api/account/look", json={"view": "scorecard"})
    assert me.delete(DEFAULTS).status_code == 204 == me.delete(DEFAULTS).status_code
    view = _new_search(me)
    assert (view["defaults"], view["budgets"]) == (None, {"for_rent": None, "for_sale": None})
    assert client_for("a@x.com").cookies["hs_view"] == "scorecard"


def test_defaults_are_checked_like_a_search(me):
    assert me.put(DEFAULTS, json={**CRITERIA, "qualitative_preferences": "x" * 501}).status_code == 422


def test_the_look_follows_to_a_new_device(me, client_for):
    new = client_for("a@x.com")
    assert "hs_view" not in new.cookies and "hs_pins" not in new.cookies
    for look in ({"view": "scorecard"}, {"pin_label": "price"}):
        assert me.patch("/api/account/look", json=look).status_code == 204
    new = client_for("a@x.com")
    assert (new.cookies["hs_view"], new.cookies["hs_pins"]) == ("scorecard", "price")
    assert me.patch("/api/account/look", json={"view": "list"}).status_code == 422


def test_the_page_can_change_the_look_cookies(client_for, me):
    me.patch("/api/account/look", json={"view": "scorecard"})
    response = me.post("/api/auth/dev", json={"email": "a@x.com"})
    look = next(c for c in response.headers.get_list("set-cookie") if c.startswith("hs_view"))
    assert "HttpOnly" not in look and "Path=/" in look and "SameSite=lax" in look


def test_deleting_the_account(ann, me, client_for, sessions):
    ann.found_homes()
    me.put(DEFAULTS, json=CRITERIA)
    ann.run(budget_max=2500)
    elsewhere, other = client_for("a@x.com"), client_for("b@x.com")
    other.post("/api/searches")
    assert me.delete("/api/account").status_code == 204
    assert "hs_session" not in me.cookies
    for browser in (me, elsewhere):
        assert browser.get("/api/me").status_code == 401
    assert other.get("/api/me").status_code == 200
    with sessions() as db:
        assert db.scalars(select(User.email)).all() == ["b@x.com"]
        assert (db.scalar(select(func.count()).select_from(Search)), db.scalar(select(func.count()).select_from(Run))) == (1, 0)
        assert [(u.user_id, u.units) for u in db.scalars(select(UsageEvent))] == [(None, 0)]  # it never started
        assert "a@x.com" in db.scalars(select(Invite.value)).all()


def test_coming_back_after_deleting_starts_empty_and_the_app_still_counts_the_use(ann, me, client_for, sessions, settings):
    with sessions.begin() as db:
        user = db.scalar(select(User))
        reserve(db, settings=settings, user_id=user.id, kind="route", units=1, run_id=None, now=datetime.now(timezone.utc))
    me.delete("/api/account")
    with sessions() as db:
        assert db.scalar(select(func.sum(UsageEvent.units))) == 1  # counts for the app's own limit
    again = client_for("a@x.com")
    assert again.get("/api/searches").json() == [] and again.get("/api/account").json()["defaults"] is None


def test_someone_who_may_not_use_the_app_can_still_see_and_delete_their_account(client_for):
    client = client_for("c@x.com", invited=False)
    assert client.get("/api/account").status_code == 200
    assert client.put(DEFAULTS, json=CRITERIA).status_code == 403
    assert client.delete("/api/account").status_code == 204


def test_a_signed_out_person_has_no_account(app, settings):
    from fastapi.testclient import TestClient

    client = TestClient(app, headers={"Origin": settings.public_origin})
    assert client.get("/api/account").status_code == 401 == client.delete("/api/account").status_code
