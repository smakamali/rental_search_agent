"""What the model wrote about a home, kept for as long as it would be told the same."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Collection, Iterator
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from rental_search_agent.api.conversation import said
from rental_search_agent.api.views import no_criteria
from rental_search_agent.db.models import Search, Summary
from rental_search_agent.db.state_codec import clean_json, state_from_json
from rental_search_agent.semantic_scoring import listing_to_text_blob
from rental_search_agent.workflows.chat_criteria import changes

CONTEXT_CHARS = 2000
_VERSION = 1  # change it to have every summary written again


@dataclass(frozen=True)
class Question:
    """What the model is asked about one home."""

    home: dict[str, Any]
    wishes: str
    context: str
    fingerprint: str


def question_about(search: Search, listing_id: str) -> Question | None:
    """None when the home is not among those on screen.

    Trips are left out: their times may not be kept, and the screen shows them beside the summary.
    """
    return next(_questions(search, [listing_id]), None)


def _questions(search: Search, listing_ids: Collection[str]) -> Iterator[Question]:
    state = state_from_json(search.state)
    wanted = {**(search.criteria or no_criteria().model_dump()), "proximity_preferences": ""}
    wishes = "\n".join(changes(no_criteria().model_dump(), wanted)) or "Nothing in particular."
    context = "\n".join(item.text for item in said(state.messages) if item.kind == "user")[-CONTEXT_CHARS:]
    for home in state.display_list:
        if home.get("id") in listing_ids:
            home = {**home, "proximity": None}
            asked = json.dumps([_VERSION, listing_to_text_blob(home), wishes, context])
            yield Question(home, wishes, context, hashlib.sha256(asked.encode()).hexdigest())


def fitting_summaries(db: Session, search: Search) -> dict[str, dict[str, Any]]:
    """What is written about the homes on screen and still fits, by home."""
    written = {row.listing_id: row for row in db.scalars(select(Summary).where(Summary.search_id == search.id))}
    questions = _questions(search, written) if written else ()
    return {
        question.home["id"]: written[question.home["id"]].result
        for question in questions
        if question.fingerprint == written[question.home["id"]].fingerprint
    }


def find_summary(db: Session, search_id: UUID, listing_id: str, fingerprint: str) -> dict[str, Any] | None:
    found = select(Summary.result).where(
        Summary.search_id == search_id, Summary.listing_id == listing_id, Summary.fingerprint == fingerprint
    )
    return db.scalar(found)


def keep_summary(db: Session, search_id: UUID, listing_id: str, fingerprint: str, result: dict[str, Any]) -> None:
    new = {"fingerprint": fingerprint, "result": clean_json(result)}
    row = insert(Summary).values(search_id=search_id, listing_id=listing_id, **new)
    db.execute(row.on_conflict_do_update(index_elements=["search_id", "listing_id"], set_=new))
