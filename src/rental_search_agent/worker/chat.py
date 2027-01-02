"""One turn of the assistant: a message in, tool calls and words out."""

from __future__ import annotations

import json
import time
from dataclasses import replace
from datetime import timedelta
from typing import Any

from openai import OpenAIError

from rental_search_agent.api.conversation import said
from rental_search_agent.api.schemas import Criteria
from rental_search_agent.api.views import criteria_to_prefs
from rental_search_agent.api_config import get_llm_client_and_model
from rental_search_agent.backends import get_search_backend
from rental_search_agent.client import _tool_result_message_index, run_agent_step_events
from rental_search_agent.db.limits import LimitReached, reserve
from rental_search_agent.db.models import Run, Search
from rental_search_agent.db.preferences import fill_empty
from rental_search_agent.db.runs import add_event
from rental_search_agent.db.searches import save_state
from rental_search_agent.db.state_codec import state_from_json
from rental_search_agent.logging_config import describe_error
from rental_search_agent.preference_apply import APPLY_TOOL_NAME
from rental_search_agent.session_runtime import Hosted, SearchRefused, set_runtime
from rental_search_agent.worker.job import Job, Stop, logger, utc_now
from rental_search_agent.worker.messages import UNRANKED, missed_cities, people_warnings, step_failed
from rental_search_agent.worker.model_messages import for_model
from rental_search_agent.workflows.agent_results import (
    answer_question,
    append_user_message,
    apply_agent_result,
    build_system_content,
)
from rental_search_agent.workflows.chat_criteria import changes, criteria_after, ranked
from rental_search_agent.workflows.state import SearchState, fetch_preferences

MAX_ROUNDS = 12
SEND_EVERY = 0.1
MODEL_TIMEOUT = 60  # seconds without a word from the model


class ChatJob(Job):
    def load(self, run: Run, search: Search) -> None:
        self.before = state_from_json(search.state)
        self.stored_criteria, self.notes = search.criteria, search.chat_notes
        self.needs, self.warnings = search.needs, search.warnings
        self.state = _with_message(self.before, run.request or {})
        self._text, self._sent_at, self._spoken = "", 0.0, False
        self._kept: list[dict] | None = None  # the homes that are saved already

    def work(self) -> None:
        prefs = criteria_to_prefs(Criteria.model_validate(self.criteria))
        set_runtime(self.principal, prefs_holder=dict(prefs), hosted=Hosted(before_search=self._before_search))
        system = {"role": "system", "content": build_system_content(prefs)}
        try:
            model, name = get_llm_client_and_model()
            events = run_agent_step_events(
                model.with_options(timeout=MODEL_TIMEOUT, max_retries=1),
                name,
                [system, *_without_system(self.state.messages)],
                checkpoint=self._checkpoint,
                max_rounds=MAX_ROUNDS,
                shown=for_model,
            )
            for event in events:
                self._pass_on(event)
        except (OpenAIError, ValueError) as error:
            logger.warning("No answer: %s", describe_error(error))
            raise Stop("assistant_unavailable") from error
        self._send_text()
        self._finish(event)

    # --- While it talks ---------------------------------------------------

    def _pass_on(self, event: dict[str, Any]) -> None:
        kind = event["type"]
        if kind == "text_delta":
            self._text += event["delta"]
            if time.monotonic() - self._sent_at >= SEND_EVERY:
                self._send_text()
        elif kind == "text_reset":
            self._text, self._spoken = "", False
            self._send("text_reset", {})
        elif kind == "round_start":
            self._send_text()
            if self._spoken:  # what comes next is said after doing something
                self._text, self._spoken = "\n\n", False
            with self.ours() as (db, run):
                self.may_go_on(db, run)
        elif kind == "tool_start":
            self._send_text()
            self._send("tool_start", {"seq": event["seq"], "label": event["label"].rstrip(". ")})
        elif kind == "tool_end":
            self._send("tool_end", {"seq": event["seq"], "ok": event["ok"]})

    def _send_text(self) -> None:
        if self._text.strip():
            self._send("text_delta", {"text": self._text})
            self._text, self._sent_at, self._spoken = "", time.monotonic(), True

    def _send(self, kind: str, payload: dict[str, Any]) -> None:
        with self.ours() as (db, run):
            self.may_go_on(db, run)
            add_event(db, self.run_id, kind, payload)

    def _before_search(self, cities: int) -> None:
        """The last look before money is spent."""
        try:
            with self.ours() as (db, run):
                self.may_go_on(db, run)
                now = utc_now()
                reserve(
                    db,
                    settings=self.settings,
                    user_id=self.user_id,
                    kind="city_search",
                    units=cities,
                    run_id=self.run_id,
                    now=now,
                )
                run.fetch_started_at = now
        except LimitReached as limit:
            raise SearchRefused(
                f"Today's city searches are used up: this needs {limit.needed} and {limit.left} "
                f"{'is' if limit.left == 1 else 'are'} left. Tell the person, and do not search again."
            ) from None

    # --- What it leaves ---------------------------------------------------

    def _checkpoint(self, messages: list[dict], listing_state: dict | None) -> None:
        """Keep homes as soon as they are paid for."""
        if not (listing_state or {}).get("fetched") or listing_state["search_master"] == self._kept:
            return
        state, criteria = self._result(messages, listing_state, None)
        found = bool(state.search_master)
        with self.sessions.begin() as db:
            search = self.search(db)
            run = self.hold(db)
            self._save(
                search,
                run,
                state,
                criteria,
                needs="ranking" if found else None,
                warnings=[*missed_cities(state), *([UNRANKED] if found else [])],
                content_days=_content_days(),
            )
            search.chat_notes = [*self.notes, *self._note(state, criteria, [])]
            cancelled = run.cancel_requested
        self._kept = listing_state["search_master"]
        if cancelled:
            raise Stop("cancelled")

    def _finish(self, done: dict[str, Any]) -> None:
        messages, listings, question = done["messages"], done["listing_state"], done["ask_user_payload"]
        state, criteria = self._result(messages, listings, question)
        if question is None and len(said(state.messages)) == len(said(self.state.messages)):
            raise Stop("assistant_unavailable")  # it did not say anything
        fetched = bool(listings and listings.get("fetched"))
        if fetched:
            warnings = people_warnings(
                replace(state, warnings=_ranking_warnings(self._new(state))), criteria["qualitative_preferences"]
            )
            needs = "ranking" if step_failed(warnings) and state.search_master else None
        else:
            needs, warnings = self._still_needed(state)
        with self.finishing() as (db, search):
            run = db.get_one(Run, self.run_id)
            filled = fill_empty(db, self.user_id, self.criteria, criteria)
            days = _content_days() if fetched else None
            self._save(search, run, state, criteria, needs=needs, warnings=warnings, content_days=days)
            search.chat_notes = [*self.notes, *self._note(state, criteria, filled)]

    def _result(
        self, messages: list[dict], listings: dict | None, question: dict | None
    ) -> tuple[SearchState, dict[str, Any]]:
        """The search after this turn, and the criteria that now describe it."""
        # Without a list shown, there is nothing to apply: what was shown before stays.
        state = apply_agent_result(
            self.state, messages=_without_system(messages), listing_state=listings, ask_user_payload=question
        )
        criteria = criteria_after(self.criteria, self.state.messages, self._new(state), state.display_list)
        if self.before.fetched_prefs is not None or (listings and listings.get("fetched")):
            # The form goes on from these homes, whatever narrowed them.
            prefs = criteria_to_prefs(Criteria.model_validate(criteria))
            state = replace(state, fetched_prefs=fetch_preferences(prefs))
        return state, criteria

    def _new(self, state: SearchState) -> list[dict]:
        return state.messages[len(_without_system(self.state.messages)) :]

    def _still_needed(self, state: SearchState) -> tuple[str | None, list[str]]:
        """Why the homes should be ranked again, unless this turn did just that."""
        if self.needs == "trips" and any(home.get("proximity") for home in state.display_list):
            return None, self.warnings
        if self.needs == "ranking" and ranked(self._new(state)):
            warnings = [warning for warning in self.warnings if warning != UNRANKED]
            return "ranking" if step_failed(warnings) else None, warnings
        return self.needs, self.warnings

    def _save(self, search: Search, run: Run, state: SearchState, criteria: dict[str, Any], **how: Any) -> None:
        now = utc_now()
        # A search that was only talked about has no criteria yet, whatever the form was filled with.
        known = criteria if state.fetched_prefs is not None or criteria != self.criteria else self.stored_criteria
        save_state(search, state, criteria=known, now=now, **how)
        # No homes, or they expired, but what was said may not stay for ever either.
        if search.content_expires_at is None or search.content_expires_at <= now:
            search.content_expires_at = now + timedelta(days=_content_days())
        run.request = None  # the conversation has it now

    def _note(self, state: SearchState, criteria: dict[str, Any], filled: list[str]) -> list[dict[str, Any]]:
        lines = [line.rstrip(".") for line in changes(self.criteria, criteria)]
        if lines:
            lines = ["Search changed", *lines]
        if filled:
            lines.append(f"Saved to your defaults: {', '.join(filled)}")
        waiting = 1 if state.pending_ask else 0  # a question stays last
        return [{"after": len(said(state.messages)) - waiting, "text": ". ".join(lines) + "."}] if lines else []


def _with_message(state: SearchState, message: dict[str, Any]) -> SearchState:
    text, selected = message.get("text"), message.get("selected") or []
    if state.pending_ask is None:
        return append_user_message(state, text or "")
    several = state.pending_ask.get("allow_multiple")
    return answer_question(state, (selected or [text]) if several else (text or selected[0]))


def _content_days() -> int:
    return get_search_backend().permissions.max_content_age_days


def _ranking_warnings(messages: list[dict]) -> list[str]:
    """What the ranking that follows a search had to say."""
    at = _tool_result_message_index(messages, APPLY_TOOL_NAME)
    return json.loads(messages[at]["content"]).get("warnings") or [] if at is not None else []


def _without_system(messages: list[dict]) -> list[dict]:
    return messages[1:] if messages and messages[0].get("role") == "system" else messages
