"""What a click does is never lost, and never waits for anything but homes being paid for."""

import threading
from types import SimpleNamespace
from unittest.mock import patch

import pytest

import rental_search_agent.auth_principal as auth
from rental_search_agent.preference_store import get_sqlite_preference_store, reset_preference_store_cache
from tests.fixtures.app_harness import running_app, say, tool_call
from tests.fixtures.live_app import TIMEOUT, Browser, SlowBackend, unanswered
from tests.fixtures.sample_data import sample_listings

PREFS = {"location": "Vancouver", "listing_type": "for_rent", "min_bedrooms": "1", "qualitative_preferences": "balcony"}
COLLAPSE = "chat_close_btn"


@pytest.fixture
def backend():
    return SlowBackend(sample_listings(2))


def chat_search(city, call_id="s1"):
    return ("", [tool_call("rental_search", {"filters": {"location": city, "min_bedrooms": 1}}, call_id)])


def start_fetch(browser, backend, label, **typed):
    backend.entered.clear()
    backend.gate.clear()
    browser.click(label, **typed)
    assert backend.entered.wait(TIMEOUT)


def texts(app, role):
    return [m["content"] for m in app.session_state["messages"] if m["role"] == role and m["content"]]


def cities(backend):
    return [f.location for f in backend.calls]


def test_message_sent_during_a_fetch_survives_another_click(tmp_path, monkeypatch, backend):
    with running_app(tmp_path, monkeypatch, prefs=PREFS, backend=backend, turns=[("Hello.", [])]) as (app, _):
        browser = Browser(app)
        start_fetch(browser, backend, "Search with preferences")
        browser.finished(browser.click("Send", message="with a balcony"), 1)
        browser.finished(browser.click(COLLAPSE), 1)
        backend.gate.set()
        browser.settle()
        assert app.session_state["chat_open"] is False
        assert [x["id"] for x in app.session_state["display_list"]] == ["Vancouver, BC-mls-001", "Vancouver, BC-mls-002"]
        assert texts(app, "user") == ["with a balcony"]
        assert texts(app, "assistant") == ["Hello."]
        assert cities(backend) == ["Vancouver, BC"]


def test_search_during_a_chat_fetch_survives_another_click(tmp_path, monkeypatch, backend):
    turns = [chat_search("Vancouver"), ("Done.", [])]
    with running_app(tmp_path, monkeypatch, prefs=PREFS, backend=backend, turns=turns) as (app, _):
        browser = Browser(app)
        start_fetch(browser, backend, "Send", message="vancouver")
        browser.finished(browser.click("Search", pref_location="Burnaby"), 1)
        assert app.session_state["user_preferences"]["location"] == "Burnaby"
        browser.finished(browser.click(COLLAPSE), 1)
        backend.gate.set()
        browser.settle()
        assert cities(backend) == ["Vancouver, BC", "Burnaby, BC"]
        assert app.session_state["display_list"][0]["id"].startswith("Burnaby")
        assert unanswered(app.session_state["messages"]) == []


def test_answer_given_during_a_fetch_survives_another_click(tmp_path, monkeypatch, backend):
    ask = ("", [tool_call("ask_user", {"prompt": "Your name?"}, "ask-1")])
    with running_app(tmp_path, monkeypatch, prefs=PREFS, backend=backend, turns=[ask, ("Hi Ada.", [])]) as (app, _):
        say(app, "hello")
        browser = Browser(app)
        start_fetch(browser, backend, "Search")
        browser.finished(browser.click("Submit", **{"ask_text_ask-1": "Ada"}), 1)
        browser.finished(browser.click("Save preferences"), 1)
        backend.gate.set()
        browser.settle()
        assert app.session_state["pending_ask"] is None
        assert any("Ada" in t for t in texts(app, "tool"))
        assert texts(app, "assistant")[-1] == "Hi Ada."
        assert unanswered(app.session_state["messages"]) == []
        assert len(app.session_state["search_master"]) == 2


def test_warning_and_progress_are_shown_after_a_click_during_a_fetch(tmp_path, monkeypatch, backend):
    with running_app(tmp_path, monkeypatch, prefs=PREFS, backend=backend) as (app, _):
        browser = Browser(app)
        start_fetch(browser, backend, "Search with preferences")
        waiting = browser.click("Save preferences", pref_budget_max="abc")
        browser.finished(waiting, 1)
        drawn = [m.delta.new_element.markdown.body for m in waiting.forward_msgs()]
        assert any('class="rsa-progress-overlay' in body for body in drawn)  # a search is running
        backend.gate.set()
        browser.settle()
        assert any("could not be parsed" in w for w in app.session_state["apply_warnings"])
        assert len(app.session_state["display_list"]) == 2


def test_click_while_the_assistant_is_thinking_does_not_wait(tmp_path, monkeypatch, backend):
    thinking, go_on = threading.Event(), threading.Event()

    def slow_model(_client, _model, _messages, *, stream, tool_choice="auto"):
        thinking.set()
        go_on.wait(TIMEOUT)
        yield {"type": "text_delta", "delta": "Hello."}
        return "Hello.", []

    with running_app(tmp_path, monkeypatch, prefs=PREFS, backend=backend) as (app, _):
        with patch("rental_search_agent.client._call_llm", slow_model):
            browser = Browser(app)
            browser.click("Send", message="hello")
            assert thinking.wait(TIMEOUT)
            quick = browser.finished(browser.click(COLLAPSE), 5)
            go_on.set()
            browser.settle()
        assert quick
        assert app.session_state["chat_open"] is False


def test_homes_found_before_the_assistant_was_interrupted_are_kept(tmp_path, monkeypatch, backend):
    thinking, go_on = threading.Event(), threading.Event()
    rounds = iter([chat_search("Burnaby")])

    def model(_client, _model, _messages, *, stream, tool_choice="auto"):
        text, calls = next(rounds, ("Found some.", []))
        if text:
            thinking.set()
            go_on.wait(TIMEOUT)
            yield {"type": "text_delta", "delta": text}
        return text, calls

    with running_app(tmp_path, monkeypatch, prefs=PREFS, backend=backend) as (app, _):
        with patch("rental_search_agent.client._call_llm", model):
            browser = Browser(app)
            browser.click("Send", message="burnaby")
            assert thinking.wait(TIMEOUT)
            quick = browser.finished(browser.click(COLLAPSE), 5)
            go_on.set()
            browser.settle()
        assert quick
        assert app.session_state["last_sort_by"] == "match_score"
        assert len(app.session_state["display_list"]) == 2


@pytest.fixture
def signed_in(tmp_path, monkeypatch):
    """Sign-in faked at the edge. Set ``.sub`` to switch user; ``None`` signs out."""
    user = SimpleNamespace(sub="A")
    monkeypatch.setenv("PREFS_DB_PATH", str(tmp_path / "prefs.db"))
    reset_preference_store_cache()
    get_sqlite_preference_store().save("A", PREFS)

    def read():
        return SimpleNamespace(is_logged_in=bool(user.sub), email=f"{user.sub}@example.com",
                               name=user.sub, picture="", sub=user.sub)

    monkeypatch.setattr(auth, "_read_st_user", read)
    monkeypatch.setattr(auth, "email_on_allowlist", lambda _email: True)
    with (
        patch("rental_search_agent.auth_principal._auth_configured", return_value=True),
        patch("streamlit.logout", lambda: setattr(user, "sub", None)),
    ):
        yield user
    reset_preference_store_cache()


@pytest.fixture
def signed_in_app(tmp_path, monkeypatch, backend, signed_in):
    with running_app(tmp_path, monkeypatch, prefs={}, backend=backend, guest=True) as (app, _):
        # The harness turns sign-in off; this test needs it on.
        with patch("rental_search_agent.auth_principal._auth_configured", return_value=True):
            app.session_state["user_preferences"] = dict(PREFS)
            app.run()
            yield app


def test_sign_out_does_not_wait_and_drops_the_search(signed_in_app, signed_in, backend):
    browser = Browser(signed_in_app)
    start_fetch(browser, backend, "Search", pref_location="Vancouver", pref_min_bedrooms="1")
    browser.finished(browser.click("Sign out"), 2)
    assert signed_in.sub is None
    browser.finished(browser.click(COLLAPSE), 2)
    backend.gate.set()
    browser.settle()
    assert signed_in_app.session_state["display_list"] == []
    assert signed_in_app.session_state["search_master"] == []


def test_another_user_never_sees_the_last_users_search(signed_in_app, signed_in, backend):
    browser = Browser(signed_in_app)
    start_fetch(browser, backend, "Search", pref_location="Vancouver", pref_min_bedrooms="1")
    signed_in.sub = "B"
    browser.finished(browser.click(COLLAPSE), 2)
    backend.gate.set()
    browser.settle()
    assert signed_in_app.session_state["search_master"] == []
    assert [m["role"] for m in signed_in_app.session_state["messages"]] == ["system"]
