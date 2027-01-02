"""One home of a search: what the model writes about it, and the way to somewhere."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter
from sqlalchemy import update

from rental_search_agent.api.deps import Db, Invited, ProblemError, Settings
from rental_search_agent.api.schemas import Route, Summary, SummaryAnswer, TripRequest
from rental_search_agent.api.searches import parse_id
from rental_search_agent.db.limits import is_paused, reserve
from rental_search_agent.db.models import UsageEvent
from rental_search_agent.db.runs import Paused, start_summary
from rental_search_agent.db.searches import NotFound, open_search
from rental_search_agent.db.state_codec import state_from_json
from rental_search_agent.trip_routes import route_to

router = APIRouter(prefix="/api/searches/{search_id}/listings/{listing_id}")


@router.post("/summary")
def get_summary(search_id: str, listing_id: str, user: Invited, db: Db, settings: Settings) -> SummaryAnswer:
    """The summary, if there is one that still fits. Otherwise a run that is writing it: ask again when it ends."""
    found, run = start_summary(
        db,
        settings=settings,
        user_id=user.id,
        search_id=parse_id(search_id),
        listing_id=listing_id,
        now=datetime.now(timezone.utc),
    )
    db.commit()
    return SummaryAnswer(summary=found and Summary.model_validate(found), run_id=run and run.id)


@router.post("/route")
def get_route(
    search_id: str, listing_id: str, body: TripRequest, user: Invited, db: Db, settings: Settings
) -> Route:
    """How to get there when leaving now. Asked from Google each time, as it may not be stored."""
    now = datetime.now(timezone.utc)
    state = state_from_json(open_search(db, user.id, parse_id(search_id), now).state)
    home = next((home for home in state.display_list if home.get("id") == listing_id), {})
    if body.trip not in (home.get("proximity") or {}) or home.get("latitude") is None or home.get("longitude") is None:
        raise NotFound
    if is_paused(db):
        raise Paused
    used = reserve(db, settings=settings, user_id=user.id, kind="route", units=1, run_id=None, now=now)
    db.commit()  # nothing is held while Google answers
    place, _, mode = body.trip.rpartition("|")
    route = route_to(home["latitude"], home["longitude"], place, mode)
    if route is None:
        db.execute(update(UsageEvent).where(UsageEvent.id == used.id).values(units=0))
        db.commit()
        raise ProblemError(502, "route_unavailable")
    return Route.model_validate(route)
