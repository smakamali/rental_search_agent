"""A message to the assistant, from the browser to the answer. The model follows a script."""

import json
import logging
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import UUID, uuid4

import httpx
import openai
import pytest
from sqlalchemy import func, select, update

from rental_search_agent.db.limits import set_paused
from rental_search_agent.db.models import Preferences, Run, RunEvent, Search, UsageEvent, User
from rental_search_agent.db.runs import recover
from rental_search_agent.worker.main import Worker
from tests.fixtures.sample_providers import sample_providers
from tests.fixtures.scripted_model import ScriptedModel, call
from tests.fixtures.service_data import CRITERIA

SEARCH = call("rental_search", filters={"min_bedrooms": 2, "location": "Vancouver, BC", "price_max": 2900})
ASK = call("ask_user", prompt="Which city?", choices=["Vancouver", "Burnaby"], allow_multiple=False)
ASK_MANY = call("ask_user", prompt="Which cities?", choices=["Vancouver", "Burnaby", "Surrey"], allow_multiple=True)
DOWN = openai.APIConnectionError(message="bad key sk-1", request=httpx.Request("POST", "https://x"))
UNRANKED = "These homes are not ranked yet. Choose Update ranking."


@pytest.fixture(autouse=True)
def source():
    with sample_providers() as backend:
        yield backend


@pytest.fixture
def worker(settings, sessions):
    return Worker(settings, sessions)


class Turn:
    """What a turn left behind."""

    def __init__(self, ann, sessions, run_id, model):
        self.model = model
        with sessions() as db:
            self.run = db.get(Run, UUID(run_id))
            self.search = db.get(Search, UUID(ann.search_id))
            rows = db.scalars(select(RunEvent).filter_by(run_id=self.run.id).order_by(RunEvent.seq)).all()
        self.events = [(e.type, e.payload) for e in rows]
        self.types = [e.type for e in rows]
        self.ended = (self.run.status, self.run.error_code)
        self.view = ann.client.get(f"/api/searches/{ann.search_id}").json()
        self.homes = self.view["homes"]
        self.said = [(i["kind"], i["text"]) for i in self.view["conversation"]]


@pytest.fixture
def send(ann):
    """Send a message, without anyone to do it yet."""

    def post(text=None, *, selected=None, question_id=None, version=None, key=None, search_id=None, client=None):
        client = client or ann.client
        if version is None:
            version = ann.client.get(f"/api/searches/{ann.search_id}").json()["version"]
        return client.post(
            f"/api/searches/{search_id or ann.search_id}/messages",
            headers={"Idempotency-Key": key or str(uuid4())},
            json={"base_version": version, "text": text, "selected": selected, "question_id": question_id},
        )

    return post


@pytest.fixture
def talk(ann, worker, sessions, send):
    """Send a message and let the worker answer it with a scripted model."""

    def turn(text=None, *rounds, answer=None, **how):
        response = send(text, **how)
        assert response.status_code == 202, response.text
        model = ScriptedModel(*rounds, answer=answer)
        with patch("rental_search_agent.worker.chat.get_llm_client_and_model", return_value=(model, "m")):
            assert worker.run_one() is True
        return Turn(ann, sessions, response.json()["run_id"], model)

    return turn


@pytest.fixture
def form(ann, worker):
    def run(action="search", **criteria):
        response = ann.run(action, **criteria)
        assert response.status_code == 202, response.text
        assert worker.run_one() is True
        return ann.client.get(f"/api/searches/{ann.search_id}").json()

    return run


def _use_up(sessions, kind, units):
    with sessions.begin() as db:
        user_id = db.scalar(select(User.id))
        db.add(UsageEvent(user_id=user_id, kind=kind, units=units, created_at=datetime.now(timezone.utc)))


def _used(sessions, kind):
    with sessions() as db:
        return db.scalar(select(func.coalesce(func.sum(UsageEvent.units), 0)).filter_by(kind=kind))


def _filter(**arguments):
    return [call("filter_listings", **arguments)]


# --- A turn that works ----------------------------------------------------


def test_a_first_message_finds_homes(talk, sessions):
    done = talk("2 bedrooms in Vancouver under 2900", [SEARCH], "I found some homes.")
    assert done.ended == ("succeeded", None)
    assert len(done.homes) > 2 and [h["rank"] for h in done.homes] == list(range(1, len(done.homes) + 1))
    assert all(h["match_pct"] is not None for h in done.homes)
    wanted = {"cities": ["Vancouver, BC"], "budget_max": 2900, "min_bedrooms": 2, "listing_type": "for_rent"}
    assert wanted.items() <= done.view["criteria"].items()
    note = (
        "Search changed. Cities: Vancouver. Rent up to $2,900. At least 2 bedrooms. "
        "Saved to your defaults: cities, budget, bedrooms."
    )
    assert done.said == [
        ("user", "2 bedrooms in Vancouver under 2900"),
        ("assistant", "I found some homes."),
        ("note", note),
    ]
    assert (done.view["warnings"], done.view["needs"], done.view["unsent"], done.view["active_run"]) == ([], None, None, None)
    assert (done.view["asked"], done.view["narrowed"]) == (None, [])
    assert done.search.content_expires_at - datetime.now(timezone.utc) > timedelta(days=29)
    assert done.view["searched_at"] is not None
    assert (_used(sessions, "chat_message"), _used(sessions, "city_search")) == (1, 1)
    assert done.run.request is None
    assert len({item["id"] for item in done.view["conversation"]}) == 3


def test_the_model_is_told_the_criteria_in_force_and_that_is_not_stored(form, talk):
    form(qualitative_preferences="quiet street")
    done = talk("Hello", "Hi.")
    system, *rest = done.model.calls[0]["messages"]
    assert system["role"] == "system" and "quiet street" in system["content"]
    assert rest[0]["role"] == "assistant" and rest[0]["tool_calls"]  # the search from the form is not lost
    assert "system" not in {m["role"] for m in done.search.state["messages"]}
    assert "Hi." in [m["content"] for m in talk("And?", "Yes.").model.calls[0]["messages"]]


def test_narrowing_costs_no_search_and_the_form_follows(form, talk, sessions):
    before = form()
    done = talk("Under 2500", _filter(price_max=2500), "These cost less.")
    assert 0 < len(done.homes) < len(before["homes"]) and all(h["price"] <= 2500 for h in done.homes)
    assert sorted(h["rank"] for h in done.homes) == list(range(1, len(done.homes) + 1))
    assert done.view["criteria"] == {**before["criteria"], "budget_max": 2500}
    assert ("note", "Search changed. Rent up to $2,500.") in [(k, t.split(" Saved")[0]) for k, t in done.said]
    assert _used(sessions, "city_search") == 1
    assert done.view["searched_at"] == before["searched_at"]
    # The form can go on from here without a new search, and keeps the limit.
    after = form("rerank", **{**done.view["criteria"], "qualitative_preferences": "balcony"})
    assert {h["id"] for h in after["homes"]} == {h["id"] for h in done.homes}


def test_narrowed_by_what_the_form_cannot_show(form, talk):
    form()
    done = talk("Nothing below 2300", _filter(price_min=2300), "Done.")
    assert done.view["narrowed"] == ["At least $2,300"]
    assert form("rerank", qualitative_preferences="balcony")["narrowed"] == []


def test_wishes_said_in_chat_are_in_the_form(form, talk):
    form()
    done = talk("I want a balcony", [call("score_listings_by_preferences", preferences_text="balcony")], "Ranked.")
    assert done.view["criteria"]["qualitative_preferences"] == "balcony"
    assert done.homes[0]["score_breakdown"]["components"]["semantic"] is not None


def test_only_talk_leaves_the_search_alone(talk, ann):
    done = talk("What can you do?", "I can search for homes.")
    assert (done.homes, done.view["criteria"]["cities"], done.search.home_count) == (None, [], None)
    assert done.said == [("user", "What can you do?"), ("assistant", "I can search for homes.")]
    assert done.search.content_expires_at is not None  # what was said goes after 30 days too
    assert ann.client.get("/api/searches").json()[0]["home_count"] is None


def test_a_chat_search_that_finds_nothing(talk):
    nothing = call("rental_search", filters={"min_bedrooms": 2, "location": "Anmore, BC"})
    done = talk("Anmore", [nothing], "Nothing there.")
    assert (done.homes, done.view["criteria"]["cities"], done.search.home_count) == ([], ["Anmore, BC"], 0)


def test_a_missed_city_is_named(talk):
    both = call("rental_search", filters={"min_bedrooms": 2, "location": ["Vancouver, BC", "Bowen Island, BC"]})
    warnings = ["Bowen Island could not be searched. Showing Vancouver only."]
    assert talk("Both", [both], "Done.").view["warnings"] == warnings
    assert talk("Thanks", "You are welcome.").view["warnings"] == warnings


def test_homes_waiting_to_be_ranked_are_once_the_chat_ranks_them(ann, sessions, talk, form):
    form()
    with sessions.begin() as db:
        db.execute(update(Search).values(needs="ranking", warnings=[UNRANKED]))
    assert talk("Hello", "Hi.").view["needs"] == "ranking"
    done = talk("Rank them", [call("score_listings_by_preferences", preferences_text="balcony")], "Ranked.")
    assert (done.view["needs"], done.view["warnings"]) == (None, [])


# --- Text as it is written ------------------------------------------------


def _text(events):
    shown = ""
    for type_, payload in events:
        shown = "" if type_ == "text_reset" else shown + payload.get("text", "") if type_ == "text_delta" else shown
    return shown


def test_text_and_steps_arrive_in_order(talk):
    done = talk("Find homes", [SEARCH], "Here are your homes, best first.")
    assert _text(done.events) == "Here are your homes, best first."
    steps = [(t, p) for t, p in done.events if t.startswith("tool")]
    assert steps[:2] == [
        ("tool_start", {"seq": 1, "label": "Searching for listings"}),
        ("tool_end", {"seq": 1, "ok": True}),
    ]
    assert done.types[0] == "run_started" and done.types[-1] == "run_finished"


def test_text_taken_back_is_reset(talk):
    class HalfAnswer(ScriptedModel):
        def _stream(self, text, calls):
            yield from super()._stream("Well, let me ", [])
            raise RuntimeError("cut off")

    with patch(f"{__name__}.ScriptedModel", HalfAnswer):
        done = talk("Hello", "", "Hi there.")
    assert done.types.index("text_reset") > done.types.index("text_delta")
    assert _text(done.events) == "Hi there."


def test_text_around_a_step_is_kept_apart(talk):
    class Talkative(ScriptedModel):
        def _stream(self, text, calls):
            yield from super()._stream(text or "Let me look.", calls)

    with patch(f"{__name__}.ScriptedModel", Talkative):
        done = talk("Find homes", [SEARCH], "Found them.")
    assert _text(done.events) == "Let me look.\n\nFound them."
    assert [t for k, t in done.said if k == "assistant"] == ["Let me look.", "Found them."]


# --- Questions ------------------------------------------------------------


def _question(view):
    item = view["conversation"][-1]
    assert item["kind"] == "question" and item["answer"] is None
    return item


def test_a_question_waits_and_is_answered_by_choice(talk, send):
    asked = talk("Homes please", [ASK])
    assert asked.ended == ("succeeded", None)
    question = _question(asked.view)
    assert (question["text"], question["choices"], question["multiple"]) == ("Which city?", ["Vancouver", "Burnaby"], False)
    done = talk(None, "Burnaby it is.", selected=["Burnaby"], question_id=question["id"])
    assert json.loads(done.model.calls[0]["messages"][-1]["content"]) == {"answer": "Burnaby"}
    assert [(i["kind"], i["answer"]) for i in done.view["conversation"]] == [
        ("user", None),
        ("question", ["Burnaby"]),
        ("assistant", None),
    ]


def test_a_question_with_several_answers(talk):
    question = _question(talk("Homes please", [ASK_MANY]).view)
    assert question["multiple"] is True
    done = talk(None, "Both.", selected=["Vancouver", "Surrey"], question_id=question["id"])
    assert json.loads(done.model.calls[0]["messages"][-1]["content"]) == {"selected": ["Vancouver", "Surrey"]}
    assert done.view["conversation"][1]["answer"] == ["Vancouver", "Surrey"]


@pytest.mark.parametrize("ask, sent", [(ASK, {"answer": "Richmond"}), (ASK_MANY, {"selected": ["Richmond"]})])
def test_a_question_answered_by_typing(talk, ask, sent):
    question = _question(talk("Homes please", [ask]).view)
    done = talk("Richmond", "Richmond it is.", question_id=question["id"])
    assert json.loads(done.model.calls[0]["messages"][-1]["content"]) == sent
    assert done.view["conversation"][1]["answer"] == ["Richmond"]


def test_what_changed_comes_before_the_question(talk):
    done = talk("Homes", [SEARCH, ASK])
    assert [k for k, _ in done.said] == ["user", "note", "question"]
    assert done.homes


@pytest.mark.parametrize("question_id", [None, "call-other"])
def test_an_answer_to_something_else_is_stale(talk, send, question_id):
    talk("Homes please", [ASK])
    assert send("Burnaby", question_id=question_id).json() == {"code": "stale"}


def test_an_answer_without_a_question_is_stale(send):
    assert send("Burnaby", question_id="call-1").json() == {"code": "stale"}


@pytest.mark.parametrize("selected", [["Paris"], ["Vancouver", "Burnaby"]])
def test_only_what_was_offered_can_be_chosen(talk, send, selected):
    question = _question(talk("Homes please", [ASK]).view)
    assert send(selected=selected, question_id=question["id"]).status_code == 422


def test_a_form_search_leaves_the_question_answerable(talk, form):
    question = _question(talk("Homes please", [ASK]).view)
    view = form()
    assert _question(view) == question and view["homes"]
    done = talk(None, "Thanks.", selected=["Burnaby"], question_id=question["id"])
    assert done.ended == ("succeeded", None)
    sent = done.model.calls[0]["messages"]
    assert sent[-1]["tool_call_id"] == question["id"] == sent[-2]["tool_calls"][0]["id"]


# --- What may be sent -----------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [{"text": None}, {"text": "  "}, {"text": "x" * 2001}, {"text": "a", "selected": ["b"]}, {"selected": []}],
)
def test_a_message_says_one_thing(send, body):
    assert send(**{"text": None, **body}).status_code == 422


def test_sent_twice_is_done_once(send, ann):
    first, again = (send("Hello", key="k", version=0).json() for _ in range(2))
    assert first == again and ann.runs() == 1


def test_not_while_something_runs(ann, send):
    run_id = ann.run().json()["run_id"]
    assert send("Hello").json() == {"code": "busy", "run_id": run_id}


def test_not_from_an_old_copy(ann, send):
    ann.found_homes()
    assert send("Hello", version=0).json() == {"code": "stale"}


def test_not_while_paused(send, sessions):
    with sessions.begin() as db:
        set_paused(db, True)
    assert send("Hello").json() == {"code": "paused"}


def test_someone_elses_search_is_not_found(send, client_for):
    assert send("Hello", client=client_for("b@x.com")).status_code == 404


def test_the_message_limit(send, sessions):
    _use_up(sessions, "chat_message", 100)
    assert send("Hello").json() == {"code": "limit_reached", "scope": "user", "needed": 1, "left": 0}


def test_what_was_sent_is_shown_while_it_is_answered(send, ann):
    send("Hello \x00there")
    view = ann.client.get(f"/api/searches/{ann.search_id}").json()
    assert (view["active_run"]["action"], view["active_run"]["message"]) == ("chat", "Hello there")
    assert (view["unsent"], view["asked"]) == (None, None)


# --- Limits, stopping and failing -----------------------------------------


def test_no_more_searches_today_is_said_in_the_chat(talk, sessions, source):
    _use_up(sessions, "city_search", 29)
    three = call("rental_search", filters={"min_bedrooms": 2, "location": ["Vancouver, BC", "Burnaby, BC", "Surrey, BC"]})
    done = talk("All three", [three], [three], "That is all for today.")
    assert source.calls == [] and done.ended == ("succeeded", None)
    heard = json.loads(done.model.calls[1]["messages"][-1]["content"])["error"]
    assert heard == "Today's city searches are used up: this needs 3 and 1 is left. Tell the person, and do not search again."
    assert done.said[-1] == ("assistant", "That is all for today.")
    assert _used(sessions, "city_search") == 29


def test_a_stopped_turn_gives_the_message_back(talk, ann, source):
    def stop(_sent):
        run = ann.client.get(f"/api/searches/{ann.search_id}").json()["active_run"]["id"]
        assert ann.client.post(f"/api/runs/{run}/cancel").status_code == 202
        return [SEARCH]

    done = talk("Find homes", answer=stop)
    assert done.ended == ("cancelled", "cancelled") and source.calls == []
    assert (done.view["unsent"], done.said, done.homes) == ("Find homes", [], None)


def test_pausing_stops_a_turn_before_it_spends(talk, sessions, source):
    def pause(_sent):
        with sessions.begin() as db:
            set_paused(db, True)
        return [SEARCH]

    done = talk("Find homes", answer=pause)
    assert done.ended == ("failed", "paused") and source.calls == []
    assert _used(sessions, "city_search") == 0


def test_stopping_during_the_search_keeps_the_homes(talk, ann, source):
    find = source.search

    def stop(filters):
        run = ann.client.get(f"/api/searches/{ann.search_id}").json()["active_run"]["id"]
        ann.client.post(f"/api/runs/{run}/cancel")
        return find(filters)

    source.search = stop
    done = talk("Find homes", [SEARCH], "never said")
    assert done.ended == ("cancelled", "cancelled")
    assert done.homes and (done.view["needs"], done.view["warnings"]) == ("ranking", [UNRANKED])
    assert (done.view["unsent"], done.said[0]) == (None, ("user", "Find homes"))
    assert done.view["criteria"]["budget_max"] == 2900


def test_a_failure_after_a_paid_search_keeps_the_homes_and_the_conversation_goes_on(talk):
    done = talk("Find homes", [SEARCH], DOWN, DOWN)
    assert done.ended == ("failed", "assistant_unavailable")
    assert done.homes and done.view["unsent"] is None
    after = talk("Are you there?", "Yes, I am.")
    assert after.said[-1] == ("assistant", "Yes, I am.")
    sent = after.model.calls[0]["messages"]
    asked = [c["id"] for m in sent for c in m.get("tool_calls") or []]
    assert asked == [m["tool_call_id"] for m in sent if m["role"] == "tool"]  # or the provider refuses it


def test_a_failure_before_anything_was_done_gives_the_message_back(talk, sessions):
    done = talk("Near 12 Main St", DOWN, DOWN)
    assert done.ended == ("failed", "assistant_unavailable")
    assert (done.view["unsent"], done.said, done.search.version) == ("Near 12 Main St", [], 0)
    assert _used(sessions, "chat_message") == 1  # it did run
    assert "sk-1" not in json.dumps([done.view, done.events])
    assert talk("Again", "Hi.").view["unsent"] is None


def test_an_empty_answer_is_a_failure(talk):
    done = talk("Hello", "")
    assert done.ended == ("failed", "assistant_unavailable") and done.view["unsent"] == "Hello"


def test_a_failed_answer_leaves_the_question_waiting(talk):
    question = _question(talk("Homes please", [ASK]).view)
    done = talk(None, DOWN, DOWN, selected=["Burnaby"], question_id=question["id"])
    assert _question(done.view) == question and done.view["unsent"] is None


def test_a_message_nobody_answered_is_given_back(send, ann, sessions):
    send("Hello")
    with sessions.begin() as db:
        assert recover(db, datetime.now(timezone.utc) + timedelta(minutes=3)) == 1
    view = ann.client.get(f"/api/searches/{ann.search_id}").json()
    assert (view["unsent"], view["conversation"], view["active_run"]) == ("Hello", [], None)
    assert _used(sessions, "chat_message") == 0


def test_an_endless_turn_ends(talk):
    done = talk("Hello", answer=lambda _sent: [call("summarize_listings")])
    assert done.ended == ("succeeded", None) and len(done.model.calls) == 12
    assert done.said[-1][0] == "assistant"


def test_what_a_provider_said_stays_out_of_sight_and_out_of_the_log(talk, caplog):
    caplog.set_level(logging.INFO)
    bowen = call("rental_search", filters={"min_bedrooms": 2, "location": "Bowen Island, BC"})
    done = talk("Near 99 Secret Ave", [bowen], "I could not search there.")
    text = json.dumps([done.view, done.events, done.search.state], default=str)
    assert "internal detail" not in text and "Actor" not in text
    assert "Secret" not in caplog.text and "internal detail" not in caplog.text


# --- Defaults -------------------------------------------------------------


def _defaults(sessions):
    with sessions() as db:
        row = db.scalar(select(Preferences))
        return row and {**row.defaults, "budgets": row.budgets}


def test_empty_defaults_are_filled_once_and_never_changed(talk, sessions):
    talk("Under 2900", [SEARCH], "Done.")
    saved = _defaults(sessions)
    assert (saved["cities"], saved["min_bedrooms"], saved["budgets"]) == (["Vancouver, BC"], 2, {"for_rent": 2900})
    assert "budget_max" not in saved
    done = talk("Under 2500 with a balcony", _filter(price_max=2500), [call("score_listings_by_preferences", preferences_text="balcony")], "Done.")
    assert done.said[-1][1].endswith("Saved to your defaults: wishes.")
    assert _defaults(sessions) == {**saved, "qualitative_preferences": "balcony"}


def test_the_form_does_not_fill_the_defaults(form, sessions):
    form()
    assert _defaults(sessions) is None


def test_criteria_from_the_form_are_not_taken_for_something_said(form, talk, sessions):
    form(**{**CRITERIA, "qualitative_preferences": "quiet"})
    talk("Under 2500", _filter(price_max=2500), "Done.")
    saved = _defaults(sessions)
    assert (saved["budgets"], saved["cities"], saved["qualitative_preferences"]) == ({"for_rent": 2500}, [], "")
