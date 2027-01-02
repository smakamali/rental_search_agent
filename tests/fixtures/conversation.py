"""Messages the way the agent loop leaves them."""

from __future__ import annotations

import json
from itertools import count

_ids = count(1)


def calls(*made: tuple[str, dict, dict], text: str = "") -> list[dict]:
    """One assistant message that calls tools, each given as (name, arguments, result), and the results."""
    ids = [f"call-{next(_ids)}" for _ in made]
    asked = [
        {"id": i, "type": "function", "function": {"name": name, "arguments": json.dumps(arguments)}}
        for i, (name, arguments, _) in zip(ids, made)
    ]
    answers = [{"role": "tool", "tool_call_id": i, "content": json.dumps(result)} for i, (*_, result) in zip(ids, made)]
    return [{"role": "assistant", "content": text, "tool_calls": asked}, *answers]


def found(homes: list[dict], **more) -> dict:
    return {"listings": homes, "total_count": len(homes), **more}
