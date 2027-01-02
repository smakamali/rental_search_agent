"""Someone's searches. All of it is for invited people, and only ever about their own."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Response

from rental_search_agent.api import views
from rental_search_agent.api.deps import Db, Invited
from rental_search_agent.api.schemas import NewSearch, Region, SearchSummary, SearchView
from rental_search_agent.db import searches as store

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
    view = views.search_view(search, store.active_run(db, search.id))
    db.commit()
    return view


@router.get("/regions")
def get_regions(_user: Invited, response: Response) -> list[Region]:
    response.headers["Cache-Control"] = "private, max-age=3600"
    return views.regions()
