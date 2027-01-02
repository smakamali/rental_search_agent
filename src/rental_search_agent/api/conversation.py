"""The stored conversation as someone reads it: what was said, asked and changed, without the tool calls."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any

from rental_search_agent.api.schemas import ChatItem


def conversation(messages: Sequence[dict], notes: Sequence[Mapping[str, Any]]) -> list[ChatItem]:
    """Everything to show, in order. A note comes after as many items as there were when it was made."""
    items = said(messages)
    placed = [(note["after"], ChatItem(id=f"note-{i}", kind="note", text=note["text"])) for i, note in enumerate(notes)]
    shown: list[ChatItem] = []
    for i, item in enumerate([*items, None]):
        shown += [note for after, note in placed if after == i or (item is None and after > i)]
        shown += [item] if item else []
    return shown


def said(messages: Sequence[dict]) -> list[ChatItem]:
    """What either side said. Only ever added to, so that the place of a note stays right."""
    answers = {m["tool_call_id"]: m.get("content") for m in messages if m.get("role") == "tool"}
    items: list[ChatItem] = []
    for message in messages:
        text = message.get("content") or ""
        if message.get("role") not in ("user", "assistant"):
            continue
        if text.strip():
            items.append(ChatItem(id=str(len(items)), kind=message["role"], text=text))
        for call in message.get("tool_calls") or []:
            if call["function"]["name"] == "ask_user":
                items.append(_question(call, answers.get(call["id"])))
    return items


def message_text(request: Mapping[str, Any]) -> str:
    """What someone sent, in words."""
    return request.get("text") or ", ".join(request.get("selected") or [])


def _question(call: dict, answer: str | None) -> ChatItem:
    asked = _object(call["function"].get("arguments"))
    given = _object(answer)
    selected = given.get("selected") if "selected" in given else [given.get("answer") or ""]
    return ChatItem(
        id=call["id"],
        kind="question",
        text=str(asked.get("prompt") or ""),
        choices=[str(choice) for choice in asked.get("choices") or []],
        multiple=bool(asked.get("allow_multiple")),
        answer=None if answer is None else [str(choice) for choice in selected],
    )


def _object(text: str | None) -> dict:
    try:
        value = json.loads(text or "{}")
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}
