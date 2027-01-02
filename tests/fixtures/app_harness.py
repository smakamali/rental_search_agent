"""Run the real Streamlit app offline, with fakes at the outer edges only."""

import json
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

import rental_search_agent
from rental_search_agent.models import RentalSearchResponse

APP = Path(rental_search_agent.__file__).with_name("streamlit_app.py")


class FakeBackend:
    """Stands in for Apify. Records filters; raises `error` when set."""

    def __init__(self, listings):
        self.listings, self.error, self.calls = listings, None, []

    def search(self, filters):
        self.calls.append(filters)
        if self.error:
            raise self.error
        return RentalSearchResponse(listings=self.listings, total_count=len(self.listings))


class FakeLLM:
    """Stands in for the JSON-mode LLM client used by analysis, summary and proximity parsing."""

    def __init__(self, reply):
        self.reply, self.calls = reply, []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        if isinstance(self.reply, Exception):
            raise self.reply
        message = SimpleNamespace(content=self.reply)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def fake_scores(listings, **_kwargs):
    """Cheapest listing scores highest."""
    cheapest = min((x["price"] for x in listings), default=1)
    return [dict(x, match_score=round(cheapest / x["price"], 4)) for x in listings]


def tool_call(name, args, call_id="call-1"):
    return {"id": call_id, "name": name, "arguments": json.dumps(args)}


@contextmanager
def running_app(tmp_path, monkeypatch, *, prefs, backend, guest=False, turns=(), summary="", analysis="{}"):
    """Yield (app, llms). `turns` are scripted (text, tool_calls) model replies, in order."""
    monkeypatch.setenv("API_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setenv("ALLOW_DEV_PRINCIPAL", "false" if guest else "true")
    prefs_path = tmp_path / "preferences.json"
    prefs_path.write_text(json.dumps(prefs), encoding="utf-8")
    script = iter(turns)

    def scripted_model(_client, _model, _messages, *, stream, tool_choice="auto"):
        text, calls = next(script)
        if text:
            yield {"type": "text_delta", "delta": text}
        return text, list(calls)

    llms = SimpleNamespace(summary=FakeLLM(summary), analysis=FakeLLM(analysis))
    pkg = "rental_search_agent."
    with (
        # A developer's own .streamlit/secrets.toml must not change who the test user is.
        patch(pkg + "auth_principal._auth_configured", return_value=False),
        patch(pkg + "adapter.get_search_backend", return_value=backend),
        patch(pkg + "preference_apply.score_listings_by_preferences", side_effect=fake_scores),
        patch(pkg + "listing_analysis.score_listings_by_preferences", side_effect=fake_scores),
        patch(pkg + "preference_store.default_preferences_file_path", return_value=prefs_path),
        patch(pkg + "client._preferences_file", return_value=prefs_path),
        patch(pkg + "client._load_env_file"),
        patch(pkg + "client._call_llm", scripted_model),
        patch(pkg + "chat_summary.get_llm_client_and_model", return_value=(llms.summary, "m")),
        patch(pkg + "listing_analysis.get_llm_client_and_model", return_value=(llms.analysis, "m")),
    ):
        app = AppTest.from_file(str(APP), default_timeout=30).run()
        if guest:
            app.session_state["user_preferences"] = dict(prefs)
            app.run()
        yield app, llms


def press(app, label):
    next(b for b in app.button if b.label == label).click()
    return app.run()


def say(app, text):
    next(t for t in app.text_input if t.label == "Message").set_value(text)
    return press(app, "Send")
