import json
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import httpx
import pytest
import uvicorn
from sqlalchemy import delete, select, update

from rental_search_agent.db.models import Run, RunEvent, UsageEvent
from rental_search_agent.db.runs import claim
from rental_search_agent.worker.main import Worker
from tests.fixtures.sample_providers import sample_providers
from tests.service.person import Person

ALL = ["run_started", "stage", "stage", "stage", "stage", "stage", "run_finished"]


@pytest.fixture(autouse=True)
def source():
    with sample_providers() as backend:
        yield backend


@pytest.fixture
def live(app):
    """The app on a real port: the test client gives an answer only once it is complete."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", timeout_graceful_shutdown=2))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.02)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=10)


@pytest.fixture
def browser(live, ann, settings):
    with _browser(live, ann, settings) as client:
        yield client


def _browser(live, person, settings):
    limits = httpx.Limits(max_connections=50)
    headers = {"Origin": settings.public_origin}
    return httpx.Client(base_url=live, cookies=dict(person.client.cookies), headers=headers, timeout=10, limits=limits)


def _read(response):
    """Each event as it arrives, as (id, type, data)."""
    event = {}
    for line in response.iter_lines():
        if line.startswith(":"):
            continue
        if line:
            name, _, value = line.partition(": ")
            event[name] = value
        elif event:
            yield event.get("id") and int(event["id"]), event["event"], json.loads(event["data"])
            event = {}


def _all(browser, run_id, after=None, headers=None):
    params = {} if after is None else {"after": after}
    with browser.stream("GET", f"/api/runs/{run_id}/events", params=params, headers=headers or {}) as response:
        assert response.status_code == 200
        return list(_read(response))


@pytest.fixture
def finished(ann, settings, sessions):
    """A run that is over."""
    run_id = ann.run().json()["run_id"]
    Worker(settings, sessions).run_one()
    return run_id


def test_events_arrive_while_the_run_is_going(ann, browser, source, settings, sessions):
    reading, fetch = threading.Event(), source.search

    def held(filters):
        assert reading.wait(timeout=10)
        return fetch(filters)

    source.search = held
    run_id = ann.run().json()["run_id"]
    with ThreadPoolExecutor(1) as pool, browser.stream("GET", f"/api/runs/{run_id}/events") as response:
        assert response.headers["content-type"].startswith("text/event-stream")
        assert response.headers["cache-control"] == "no-store, no-transform"
        assert response.headers["x-accel-buffering"] == "no"
        done = pool.submit(Worker(settings, sessions).run_one)
        events = _read(response)
        for event in events:
            if event[2] == {"stage": "search"}:
                break
        reading.set()
        rest = [(kind, data) for _, kind, data in events]
        assert done.result(timeout=10)
    assert rest == [("stage", {"stage": "commute"}), ("stage", {"stage": "limits"}), ("stage", {"stage": "rank"}), ("run_finished", {})]


def test_the_stream_ends_after_the_last_event(browser, finished):
    events = _all(browser, finished)
    assert [e[0] for e in events] == [1, 2, 3, 4, 5, 6, 7]
    assert [e[1] for e in events] == ALL


def test_reconnecting_gets_only_what_was_missed(browser, finished):
    for missed in (
        _all(browser, finished, after=3),
        _all(browser, finished, headers={"Last-Event-ID": "3"}),
        _all(browser, finished, after=0, headers={"Last-Event-ID": "3"}),
    ):
        assert [e[0] for e in missed] == [4, 5, 6, 7]


def test_reconnecting_after_the_end_still_ends(browser, finished):
    assert [e[1] for e in _all(browser, finished, after=7)] == ["run_finished"]


@pytest.mark.parametrize("value", ["x", "-1", "99999999999999999999"])
def test_a_strange_last_event_id_does_no_harm(browser, finished, value):
    assert _all(browser, finished, headers={"Last-Event-ID": value})[-1][1] == "run_finished"


@pytest.mark.parametrize(
    "status, code, last",
    [
        ("succeeded", None, ("run_finished", {})),
        ("failed", "source_unavailable", ("run_failed", {"code": "source_unavailable"})),
        ("cancelled", "cancelled", ("run_failed", {"code": "cancelled"})),
    ],
)
def test_a_finished_run_whose_events_are_gone_still_ends(browser, finished, sessions, status, code, last):
    with sessions.begin() as db:
        db.execute(delete(RunEvent))
        db.execute(update(Run).values(status=status, error_code=code))
    assert [e[1:] for e in _all(browser, finished)] == [last]


def test_someone_elses_run_is_not_found(live, finished, client_for, sessions, settings):
    with _browser(live, Person(client_for("b@x.com"), sessions), settings) as bob:
        for run_id in (finished, uuid4(), "1"):
            for answer in (bob.get(f"/api/runs/{run_id}/events"), bob.post(f"/api/runs/{run_id}/cancel")):
                assert (answer.status_code, answer.json()) == (404, {"code": "not_found"})


def test_signed_out_and_uninvited_get_no_events(live, finished, client_for, invite, browser):
    answer = httpx.get(f"{live}/api/runs/{finished}/events")
    assert (answer.status_code, answer.json()["code"]) == (401, "signed_out")
    invite("a@x.com", "revoked")
    answer = browser.get(f"/api/runs/{finished}/events")
    assert (answer.status_code, answer.json()["code"]) == (403, "not_invited")


def test_thirty_open_streams_leave_the_app_responsive(ann, browser):
    run_id = ann.run().json()["run_id"]
    streams = [browser.stream("GET", f"/api/runs/{run_id}/events") for _ in range(30)]
    try:
        assert all(s.__enter__().status_code == 200 for s in streams)
        time.sleep(1)
        times = []
        for _ in range(10):
            start = time.perf_counter()
            assert browser.get("/api/me").status_code == 200
            times.append(time.perf_counter() - start)
    finally:
        for s in streams:
            s.__exit__(None, None, None)
    # Streams that used up the connections would slow every request, and a busy computer only some.
    assert sorted(times)[5] < 1, times


def test_a_dead_worker_is_noticed_without_a_worker(ann, browser, sessions):
    run_id = ann.run().json()["run_id"]
    with sessions.begin() as db:
        claim(db, "gone", datetime.now(timezone.utc) - timedelta(seconds=61))
    events = _all(browser, run_id)
    assert events[-1][1:] == ("run_failed", {"code": "worker_lost"})


# --- Cancel ---------------------------------------------------------------


def _state(sessions, run_id):
    with sessions() as db:
        run = db.get(Run, UUID(run_id))
        units = db.scalar(select(UsageEvent.units).filter_by(run_id=run.id))
        last = db.scalar(select(RunEvent.payload).filter_by(run_id=run.id).order_by(RunEvent.seq.desc()).limit(1))
        return run.status, run.cancel_requested, units, last


@pytest.mark.parametrize("action", ["search", "rerank"])
def test_cancelling_a_queued_run_costs_nothing(ann, sessions, settings, action):
    if action == "rerank":
        ann.found_homes()
    run_id = ann.run(action).json()["run_id"]
    assert ann.client.post(f"/api/runs/{run_id}/cancel").status_code == 202
    assert _state(sessions, run_id) == ("cancelled", False, 0, {"code": "cancelled"})
    assert Worker(settings, sessions).run_one() is False
    assert ann.run(action).status_code == 202


def test_cancelling_a_running_run_asks_the_worker(ann, sessions):
    run_id = ann.run().json()["run_id"]
    with sessions.begin() as db:
        claim(db, "w1", datetime.now(timezone.utc))
    assert ann.client.post(f"/api/runs/{run_id}/cancel").status_code == 202
    assert _state(sessions, run_id) == ("running", True, 1, {})


def test_cancelling_a_finished_run_changes_nothing(ann, finished, sessions):
    before = _state(sessions, finished)
    assert ann.client.post(f"/api/runs/{finished}/cancel").status_code == 202
    assert _state(sessions, finished) == before == ("succeeded", False, 1, {})
