"""The homes on screen as a spreadsheet, in the order they are in there."""

from __future__ import annotations

from datetime import datetime, timezone
from math import inf
from typing import Any, Literal

from fastapi import APIRouter, Response

from rental_search_agent.api.deps import Db, Invited
from rental_search_agent.api.schemas import Criteria
from rental_search_agent.api.searches import parse_id
from rental_search_agent.api.views import criteria_to_prefs
from rental_search_agent.db.runs import NotReady
from rental_search_agent.db.searches import open_search
from rental_search_agent.db.state_codec import state_from_json
from rental_search_agent.db.summaries import fitting_summaries
from rental_search_agent.export_results import format_active_filters, prepare_export
from rental_search_agent.listing_display import listing_rank, match_score_display
from rental_search_agent.workflows.chat_criteria import narrowed_by

router = APIRouter(prefix="/api/searches/{search_id}")

Sort = Literal["match", "price", "commute"]
_SORTED_BY = {"match": "Best match", "price": "Price: low to high", "commute": "Shortest trip"}


@router.get("/export", response_class=Response)
def export_homes(
    search_id: str, format: Literal["csv", "xlsx"], user: Invited, db: Db, sort: Sort = "match"
) -> Response:
    """Costs nothing: only summaries that were already written are in it."""
    search = open_search(db, user.id, parse_id(search_id), datetime.now(timezone.utc))
    state = state_from_json(search.state)
    if not state.display_list:
        raise NotReady
    # The screens do not show agents either.
    homes = [{**home, "agent_name": None} for home in sorted(state.display_list, key=lambda home: _place(home, sort))]
    criteria = format_active_filters(criteria_to_prefs(Criteria.model_validate(search.criteria)))
    made = prepare_export(
        homes,
        scope="filtered",
        format=format,
        sort_by=sort,
        sort_label=_SORTED_BY[sort],
        filters_text="; ".join([criteria, *narrowed_by(state.messages, state.display_list)]),
        analysis_by_id={
            listing_id: {"ai_listing_summary": s["text"], "key_matches": s["matches"], "key_gaps": s["gaps"]}
            for listing_id, s in fitting_summaries(db, search).items()
        },
    )
    db.commit()
    headers = {"Content-Disposition": f'attachment; filename="{made.filename}"', "Cache-Control": "no-store"}
    return Response(made.data, media_type=made.mime_type, headers=headers)


def _place(home: dict[str, Any], sort: Sort) -> tuple[float, int]:
    """The same order as web/src/lib/sort.ts: what is not known comes last, and equals by rank."""
    if sort == "price":
        value = home.get("price") or None
    elif sort == "commute":
        value = (next(iter((home.get("proximity") or {}).values()), None) or {}).get("duration_min")
    else:
        match = match_score_display(home)[0]
        value = None if match is None else -match
    return inf if value is None else value, listing_rank(home, 0)
