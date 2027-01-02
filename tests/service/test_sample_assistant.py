"""The made-up assistant, summaries and routes behind ``dev_service.py --samples``."""

from uuid import uuid4

import pytest

from rental_search_agent.worker.main import Worker
from tests.fixtures.sample_providers import sample_providers


@pytest.fixture(autouse=True)
def samples():
    with sample_providers():
        yield


@pytest.fixture
def worker(settings, sessions):
    return Worker(settings, sessions)


@pytest.fixture
def say(ann, worker):
    def turn(**message):
        url = f"/api/searches/{ann.search_id}"
        body = {"base_version": ann.client.get(url).json()["version"], **message}
        sent = ann.client.post(f"{url}/messages", headers={"Idempotency-Key": str(uuid4())}, json=body)
        assert sent.status_code == 202, sent.text
        assert worker.run_one() is True
        return ann.client.get(url).json()

    return turn


def test_it_searches_narrows_and_compares(say):
    view = say(text="Find 2 bedroom homes in Vancouver up to $2,900")
    found = len(view["homes"])
    assert found > 3 and view["criteria"]["budget_max"] == 2900
    answer = view["conversation"][1]["text"]
    assert f"**{found} homes**" in answer and "sample" in answer
    view = say(text="Show only houses")
    assert 0 < len(view["homes"]) < found and view["narrowed"]
    view = say(text="up to $2,500")
    assert view["criteria"]["budget_max"] == 2500 and all(home["price"] <= 2500 for home in view["homes"])
    assert "1. " in say(text="Compare the best three")["conversation"][-1]["text"]


def test_it_can_ask_and_uses_the_answer(say):
    question = say(text="Help me choose a city")["conversation"][-1]
    assert (question["kind"], question["choices"], question["multiple"]) == ("question", ["Vancouver", "Burnaby"], True)
    view = say(question_id=question["id"], selected=["Burnaby"])
    assert view["criteria"]["cities"] == ["Burnaby, BC"] and view["homes"]


def test_it_can_fail_and_says_what_it_is(say):
    view = say(text="Pretend to be down")
    assert view["unsent"] == "Pretend to be down"
    assert "sample" in say(text="What is the meaning of life?")["conversation"][-1]["text"]


def test_summaries_and_routes_are_made_up_too(say, ann, worker):
    view = say(text="Find 2 bedroom homes in Vancouver up to $2,900")
    home = f"/api/searches/{ann.search_id}/listings/{view['homes'][0]['id']}"
    assert ann.client.post(f"{home}/summary").json()["run_id"]
    assert worker.run_one() is True
    assert "sample" in ann.client.post(f"{home}/summary").json()["summary"]["text"]
    ann.run("rerank", **{**view["criteria"], "proximity_preferences": "40 min by transit to Waterfront Station"})
    assert worker.run_one() is True
    route = ann.client.post(f"{home}/route", json={"trip": "Waterfront Station|transit"})
    assert route.status_code == 200, route.text
    assert [part["mode"] for part in route.json()["parts"]] == ["walk", "transit", "walk"]
