"""Someone's searches. All of it is for invited people, and only ever about their own."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Response

from rental_search_agent.api import views
from rental_search_agent.api.deps import Db, Invited, Settings
from rental_search_agent.api.schemas import (
    Message,
    NewRun,
    NewSearch,
    Region,
    RunRequest,
    SearchChange,
    SearchSummary,
    SearchView,
)
from rental_search_agent.db import searches as store
from rental_search_agent.db.preferences import defaults_of
from rental_search_agent.db.runs import delete_search, start_chat, start_run

router = APIRouter(prefix="/api")


def parse_id(text: str) -> UUID:
    """An address that cannot be an id is no different from one that does not exist."""
    try:
        return UUID(text)
    except ValueError:
        raise store.NotFound from None


@router.get("/searches")
def list_searches(user: Invited, db: Db) -> list[SearchSummary]:
    return [views.search_summary(row) for row in store.list_searches(db, user.id)]


@router.post("/searches")
def create_search(user: Invited, db: Db) -> NewSearch:
    search_id = store.new_search(db, user.id)
    db.commit()
    return NewSearch(id=search_id)


@router.get("/searches/{search_id}")
def get_search(search_id: str, user: Invited, db: Db) -> SearchView:
    search = store.open_search(db, user.id, parse_id(search_id), datetime.now(timezone.utc))
    active = store.active_run(db, search.id)
    asked, unsent, defaults = store.asked_for(db, search), store.unsent(db, search), defaults_of(db, user.id)
    view = views.search_view(search, active, asked, unsent, defaults)
    db.commit()
    return view


@router.patch("/searches/{search_id}", status_code=204)
def change_search(search_id: str, body: SearchChange, user: Invited, db: Db) -> None:
    """Name it, or keep it at the top of the list. The homes stay as they are."""
    search = store.lock_search(db, user.id, parse_id(search_id))
    for name, value in body.model_dump(exclude_none=True).items():
        setattr(search, name, value)
    db.commit()


@router.delete("/searches/{search_id}", status_code=204)
def remove_search(search_id: str, user: Invited, db: Db) -> None:
    delete_search(db, user.id, parse_id(search_id), datetime.now(timezone.utc))
    db.commit()


@router.post("/searches/{search_id}/runs", status_code=202)
def run_search(
    search_id: str,
    body: RunRequest,
    idempotency_key: Annotated[str, Header(min_length=1, max_length=100)],
    user: Invited,
    db: Db,
    settings: Settings,
) -> NewRun:
    """Queue a search or a new ranking. The worker does it; this only answers."""
    run = start_run(
        db,
        settings=settings,
        user_id=user.id,
        search_id=parse_id(search_id),
        key=idempotency_key,
        action=body.action,
        criteria=body.criteria,
        fresh=body.fresh,
        base_version=body.base_version,
        now=datetime.now(timezone.utc),
    )
    db.commit()
    return NewRun(run_id=run.id)


@router.post("/searches/{search_id}/messages", status_code=202)
def send_message(
    search_id: str,
    body: Message,
    idempotency_key: Annotated[str, Header(min_length=1, max_length=100)],
    user: Invited,
    db: Db,
    settings: Settings,
) -> NewRun:
    """Queue a message for the assistant. Its answer comes as the events of the run."""
    run = start_chat(
        db,
        settings=settings,
        user_id=user.id,
        search_id=parse_id(search_id),
        key=idempotency_key,
        message=body.model_dump(exclude={"base_version"}, exclude_none=True),
        base_version=body.base_version,
        now=datetime.now(timezone.utc),
    )
    db.commit()
    return NewRun(run_id=run.id)


@router.get("/regions")
def get_regions(_user: Invited, response: Response) -> list[Region]:
    response.headers["Cache-Control"] = "private, max-age=3600"
    return views.regions()
