import json
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select

from rental_search_agent.db.models import Run, Search, User
from rental_search_agent.db.searches import NotFound, open_search, save_state
from rental_search_agent.db.state_codec import state_from_json
from tests.fixtures.service_data import CRITERIA, TRIP_KEY, searched_state

NOW = datetime(2027, 3, 1, 12, tzinfo=timezone.utc)


def _save(db, search, state=None, now=NOW, **change):
    values = {"criteria": CRITERIA, "needs": None, "warnings": [], "now": now, "content_days": 30, **change}
    save_state(search, state or searched_state(), **values)
    search.active_at = now


@pytest.fixture
def saved(sessions):
    """The ids of someone and of a search of theirs that found two homes."""

    def make(email="a@x.com", **change):
        with sessions.begin() as db:
            user = db.scalar(select(User).filter_by(email=email))
            if user is None:
                user = User(google_sub=f"dev:{email}", email=email)
                db.add(user)
                db.flush()
            search = Search(user_id=user.id)
            db.add(search)
            _save(db, search, **change)
            db.flush()
            return user.id, search.id

    return make


@contextmanager
def _statements(engine):
    seen = []

    def record(_conn, _cursor, statement, *_):
        seen.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        yield seen
    finally:
        event.remove(engine, "before_cursor_execute", record)


# --- Who may see what -----------------------------------------------------


def test_someone_elses_search_is_not_found(client_for, saved):
    _, search_id = saved("a@x.com", now=datetime.now(timezone.utc))
    assert client_for("a@x.com").get(f"/api/searches/{search_id}").status_code == 200
    other = client_for("b@x.com")
    theirs, made_up = (other.get(f"/api/searches/{i}") for i in (search_id, uuid4()))
    assert (theirs.status_code, theirs.json()) == (404, {"code": "not_found"}) == (made_up.status_code, made_up.json())
    assert other.get("/api/searches").json() == []


@pytest.mark.parametrize("name", ["sample-rent", "1", "%00"])
def test_an_address_that_is_not_an_id_is_not_found(client_for, name):
    response = client_for("a@x.com").get(f"/api/searches/{name}")
    assert (response.status_code, response.json()["code"]) == (404, "not_found")


@pytest.mark.parametrize("method, path", [("GET", "/api/searches"), ("POST", "/api/searches"), ("GET", f"/api/searches/{uuid4()}"), ("GET", "/api/regions")])
def test_signed_out_and_uninvited(app, settings, client_for, method, path):
    nobody = TestClient(app, headers={"Origin": settings.public_origin}).request(method, path)
    assert (nobody.status_code, nobody.json()["code"]) == (401, "signed_out")
    waiting = client_for("a@x.com", invited=False).request(method, path)
    assert (waiting.status_code, waiting.json()["code"]) == (403, "not_invited")


# --- What is sent ---------------------------------------------------------


def test_a_search_as_the_browser_sees_it(client_for, saved):
    _, search_id = saved(now=datetime.now(timezone.utc), warnings=["One city was missed."])
    view = client_for("a@x.com").get(f"/api/searches/{search_id}").json()
    assert view["id"] == str(search_id) and view["version"] == 1 and view["criteria"] == CRITERIA
    assert [home["rank"] for home in view["homes"]] == [1, 2]
    assert view["fetch_fields"] == ["listing_type", "cities", "budget_max", "min_bedrooms", "max_bedrooms", "min_bathrooms", "min_sqft"]
    assert view["warnings"] == ["One city was missed."]
    assert (view["needs"], view["can_rerank"], view["expired"], view["active_run"]) == (None, True, False, None)


def test_a_search_that_found_nothing_cannot_be_ranked_again(client_for, saved):
    _, search_id = saved(now=datetime.now(timezone.utc), state=searched_state(0))
    view = client_for("a@x.com").get(f"/api/searches/{search_id}").json()
    assert (view["homes"], view["can_rerank"]) == ([], False)


@pytest.mark.parametrize("kind", ["search", "rerank"])
def test_the_active_run_is_named(client_for, saved, sessions, kind):
    user_id, search_id = saved(now=datetime.now(timezone.utc))
    with sessions.begin() as db:
        db.add(Run(user_id=user_id, search_id=search_id, kind=kind, status="failed", idempotency_key="1", criteria=CRITERIA))
        run = Run(user_id=user_id, search_id=search_id, kind=kind, status="running", idempotency_key="2", criteria=CRITERIA)
        db.add(run)
    view = client_for("a@x.com").get(f"/api/searches/{search_id}").json()
    assert view["active_run"] == {"id": str(run.id), "action": kind, "message": None}


def test_new_search_reuses_an_empty_one(client_for, sessions):
    client = client_for("a@x.com")
    first = client.post("/api/searches").json()["id"]
    assert client.post("/api/searches").json()["id"] == first
    view = client.get(f"/api/searches/{first}").json()
    assert (view["homes"], view["criteria"]["cities"], view["can_rerank"]) == (None, [], False)
    assert client_for("b@x.com").post("/api/searches").json()["id"] != first
    with sessions.begin() as db:
        _save(db, db.get(Search, UUID(first)))
    assert client.post("/api/searches").json()["id"] != first


def test_an_empty_search_that_is_running_is_not_reused(client_for, sessions):
    client = client_for("a@x.com")
    first = client.post("/api/searches").json()["id"]
    with sessions.begin() as db:
        search = db.get(Search, UUID(first))
        db.add(Run(user_id=search.user_id, search_id=search.id, kind="search", idempotency_key="1", criteria=CRITERIA))
    assert client.post("/api/searches").json()["id"] != first


def test_the_list_is_newest_first_and_short(client_for, saved):
    ids = [str(saved(now=NOW + timedelta(minutes=i))[1]) for i in range(52)]
    listed = client_for("a@x.com").get("/api/searches").json()
    assert [row["id"] for row in listed] == ids[:1:-1]
    assert (listed[0]["home_count"], listed[0]["expired"], listed[0]["criteria"]) == (2, False, CRITERIA)


def test_the_list_does_not_load_homes(client_for, engine, saved):
    saved()
    client = client_for("a@x.com")
    with _statements(engine) as seen:
        assert len(client.get("/api/searches").json()) == 1
    assert any("FROM searches" in s for s in seen)
    assert not any("searches.state" in s for s in seen)


# --- Saving and expiry ----------------------------------------------------


def _open(sessions, user_id, search_id, now):
    with sessions.begin() as db:
        open_search(db, user_id, search_id, now)
    with sessions() as db:
        return db.get(Search, search_id)


def test_open_search_checks_the_owner(sessions, saved):
    _, search_id = saved()
    with sessions() as db, pytest.raises(NotFound):
        open_search(db, uuid4(), search_id, NOW)


def test_saving_what_postgres_cannot_store(sessions, saved):
    state = searched_state()
    state.display_list[0].update(description="Bright\x00 suite", sqft=float("nan"))
    _, search_id = saved(state=state, criteria={**CRITERIA, "qualitative_preferences": "quiet\x00"}, warnings=["a\x00b"])
    with sessions() as db:
        search = db.get(Search, search_id)
    assert search.state["display_list"][0]["description"] == "Bright suite"
    assert (search.criteria["qualitative_preferences"], search.warnings) == ("quiet", ["ab"])


def test_ranking_again_does_not_give_homes_more_time(sessions, saved):
    _, search_id = saved()
    with sessions.begin() as db:
        _save(db, db.get(Search, search_id), now=NOW + timedelta(days=5), content_days=None)
    with sessions() as db:
        search = db.get(Search, search_id)
    assert (search.version, search.content_expires_at) == (2, NOW + timedelta(days=30))


def test_homes_expire_after_30_days_but_criteria_stay(sessions, saved, client_for):
    user_id, search_id = saved(needs="ranking", warnings=["Old"])
    before = _open(sessions, user_id, search_id, NOW + timedelta(days=30, seconds=-1))
    assert (before.expired, before.home_count) == (False, 2)
    after = _open(sessions, user_id, search_id, NOW + timedelta(days=30))
    assert (after.state, after.home_count, after.expired, after.needs, after.warnings) == (None, None, True, None, [])
    assert after.criteria == CRITERIA
    view = client_for("a@x.com").get(f"/api/searches/{search_id}").json()
    assert (view["homes"], view["expired"], view["criteria"], view["can_rerank"]) == (None, True, CRITERIA, False)


def test_trips_go_after_a_day_away_and_homes_stay(sessions, saved):
    user_id, search_id = saved()
    later = NOW + timedelta(hours=24)
    same = _open(sessions, user_id, search_id, later)
    assert "23 min" in json.dumps(same.state) and same.needs is None and same.active_at == later

    gone = _open(sessions, user_id, search_id, later + timedelta(hours=24, seconds=1))
    text = json.dumps(gone.state)
    assert not [word for word in ("23 min", "duration_min", "distance_km") if word in text]
    state = state_from_json(gone.state)
    assert [home["rank"] for home in state.display_list] == [1, 2]
    assert all(home["match_score"] for home in state.display_list)
    trips = [i for h in state.display_list for i in h["score_breakdown"]["checklist"] if i["id"] == f"proximity:{TRIP_KEY}"]
    assert [(t["observed"], t["status"], t["score"], t["required"]) for t in trips] == [(None, "unknown", None, "40 min")] * 2
    assert all(h["score_breakdown"]["components"]["proximity"] is None for h in state.display_list)
    assert (gone.needs, gone.home_count) == ("trips", 2)
    assert state.raw_listings() and state.last_filters()


def test_homes_waiting_to_be_ranked_still_say_so(sessions, saved):
    user_id, search_id = saved(needs="ranking")
    assert _open(sessions, user_id, search_id, NOW + timedelta(days=2)).needs == "ranking"


def test_a_search_without_trips_needs_nothing(sessions, saved):
    state = searched_state()
    for home in state.display_list:
        home["proximity"] = None
    user_id, search_id = saved(state=state)
    search = _open(sessions, user_id, search_id, NOW + timedelta(days=2))
    assert search.needs is None and "apply-" in json.dumps(search.state)


@pytest.mark.parametrize("days", [2, 31])
def test_nothing_expires_under_a_run(sessions, saved, days):
    user_id, search_id = saved()
    with sessions.begin() as db:
        db.add(Run(user_id=user_id, search_id=search_id, kind="rerank", status="running", idempotency_key="1", criteria=CRITERIA))
    search = _open(sessions, user_id, search_id, NOW + timedelta(days=days))
    assert "23 min" in json.dumps(search.state) and search.expired is False


# --- Naming, saving and deleting ------------------------------------------


def test_naming_and_saving(client_for, saved):
    _, search_id = saved(now=datetime.now(timezone.utc))
    client, url = client_for("a@x.com"), f"/api/searches/{search_id}"
    before = client.get(url).json()
    assert (before["title"], before["saved"]) == (None, False)
    assert client.patch(url, json={"title": "  Near work ", "saved": True}).status_code == 204
    after = client.get(url).json()
    assert after == {**before, "title": "Near work", "saved": True}  # the version too, so no other tab is out of date
    assert client.patch(url, json={"saved": False}).status_code == 204
    assert [(s["title"], s["saved"]) for s in client.get("/api/searches").json()] == [("Near work", False)]


@pytest.mark.parametrize("change", [{"title": ""}, {"title": "   "}, {"title": "x" * 81}, {}, {"title": None}])
def test_a_name_has_to_say_something(client_for, saved, change):
    _, search_id = saved()
    assert client_for("a@x.com").patch(f"/api/searches/{search_id}", json=change).status_code == 422


def test_saved_searches_come_first_and_are_never_left_out(client_for, saved, sessions):
    ids = [str(saved(now=NOW + timedelta(minutes=i))[1]) for i in range(54)]
    with sessions.begin() as db:
        for old in ids[:2]:
            db.get(Search, UUID(old)).saved = True
    listed = [row["id"] for row in client_for("a@x.com").get("/api/searches").json()]
    assert listed[:2] == [ids[1], ids[0]] and listed[2:] == ids[:3:-1]


def test_deleting_a_search(client_for, saved, sessions):
    _, search_id = saved(now=datetime.now(timezone.utc))
    client = client_for("a@x.com")
    assert client.delete(f"/api/searches/{search_id}").status_code == 204
    assert client.get(f"/api/searches/{search_id}").status_code == 404 and client.get("/api/searches").json() == []
    assert client.delete(f"/api/searches/{search_id}").status_code == 404


def test_deleting_gives_back_what_was_not_started_and_counts_the_rest(ann, sessions):
    """A run a worker has begun may have been paid for."""
    for status, units in (("queued", 0), ("running", 1)):
        run_id = ann.run().json()["run_id"]
        with sessions.begin() as db:
            run = db.get(Run, UUID(run_id))
            run.status, run.worker = status, None if status == "queued" else "w1"
        ann.client.delete(f"/api/searches/{ann.search_id}")
        assert ann.usage()[-1] == ("city_search", units) and ann.runs() == 0
        ann.search_id = ann.client.post("/api/searches").json()["id"]


def test_nobody_else_can_name_save_or_delete_it(client_for, saved):
    _, search_id = saved()
    url, other = f"/api/searches/{search_id}", client_for("b@x.com")
    assert other.patch(url, json={"saved": True}).status_code == 404 and other.delete(url).status_code == 404


def test_an_empty_search_that_was_named_is_not_handed_out_as_new(client_for):
    client = client_for("a@x.com")
    first = client.post("/api/searches").json()["id"]
    client.patch(f"/api/searches/{first}", json={"title": "Later"})
    assert client.post("/api/searches").json()["id"] != first
