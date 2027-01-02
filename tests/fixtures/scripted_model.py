"""A language model that says what it is told to, in the shape the OpenAI client answers in."""

from __future__ import annotations

import json
from itertools import count
from types import SimpleNamespace as Obj
from typing import Any, Callable, Union

# What the model does in one round: say something, call tools, or fail.
Round = Union[str, list[tuple[str, dict]], Exception]
_ids = count(1)


def call(name: str, **arguments: Any) -> tuple[str, dict]:
    return name, arguments


class ScriptedModel:
    """``answer`` gets what the model was sent and decides. Without it, the rounds are used in order.

    A ``stubborn`` one calls tools even when it is told not to.
    """

    def __init__(self, *rounds: Round, answer: Callable[[dict], Round] | None = None, stubborn: bool = False) -> None:
        self.rounds, self.answer, self.stubborn = list(rounds), answer, stubborn
        self.calls: list[dict] = []
        self.chat = Obj(completions=Obj(create=self._create))

    def with_options(self, **_options: Any) -> ScriptedModel:
        return self

    def _create(self, **sent: Any):
        self.calls.append(sent)
        said = self.answer(sent) if self.answer else self.rounds.pop(0)
        if isinstance(said, Exception):
            raise said
        text, tools = (said, []) if isinstance(said, str) else ("", said)
        if sent.get("tool_choice") == "none" and not self.stubborn:
            text, tools = text or "That is as far as I got.", []
        calls = [
            Obj(index=i, id=f"call-{next(_ids)}", function=Obj(name=name, arguments=json.dumps(arguments)))
            for i, (name, arguments) in enumerate(tools)
        ]
        if not sent.get("stream"):
            return Obj(choices=[Obj(message=Obj(content=text, tool_calls=calls))])
        return self._stream(text, calls)

    def _stream(self, text: str, calls: list):
        for i in range(0, len(text), 8):
            yield Obj(choices=[Obj(delta=Obj(content=text[i : i + 8], tool_calls=None))])
        if calls:
            yield Obj(choices=[Obj(delta=Obj(content=None, tool_calls=calls))])
