"""Following a run as it happens, and cancelling it."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator
from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session, sessionmaker
from sse_starlette import EventSourceResponse, ServerSentEvent

from rental_search_agent.api.deps import Db, Invited, invited_user, signed_in_user
from rental_search_agent.api.searches import parse_id
from rental_search_agent.db.runs import events_after, recover, request_cancel, run_of

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api")

READ_EVERY = 0.3
RECOVER_EVERY = 5
_LARGEST = 2**31 - 1


@router.get("/runs/{run_id}/events", response_class=EventSourceResponse)
async def follow_run(
    run_id: str,
    request: Request,
    after: Annotated[int, Query(ge=0, le=_LARGEST)] = 0,
    last_event_id: Annotated[str | None, Header()] = None,
) -> Response:
    """Server-sent events: ``id`` is the number of the event, ``event`` its type, ``data`` JSON."""
    sessions = request.app.state.sessions

    def check() -> UUID:
        # Not the usual dependencies: they would keep a connection for as long as the stream is open.
        with sessions() as db:
            settings = request.app.state.settings
            user = invited_user(signed_in_user(request, db, settings), db, settings)
            return run_of(db, user.id, parse_id(run_id)).id

    found = await run_in_threadpool(check)
    if last_event_id and last_event_id.isdecimal():  # a browser that reconnects by itself sends this
        after = min(int(last_event_id), _LARGEST)
    return EventSourceResponse(
        _events(sessions, found, after),
        ping=15,  # the web server in front gives up after 30 quiet seconds
        headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"},
    )


async def _events(sessions: sessionmaker[Session], run_id: UUID, after: int) -> AsyncIterator[ServerSentEvent]:
    recovered = float("-inf")
    while True:
        if time.monotonic() - recovered >= RECOVER_EVERY:
            await run_in_threadpool(_recover, sessions)
            recovered = time.monotonic()
        events, ended = await run_in_threadpool(_read, sessions, run_id, after)
        for seq, type_, payload in events:
            after = seq or after
            yield ServerSentEvent(id=seq and str(seq), event=type_, data=json.dumps(payload))
        if ended:
            return
        await asyncio.sleep(READ_EVERY)


def _read(sessions: sessionmaker[Session], run_id: UUID, after: int):
    with sessions() as db:
        return events_after(db, run_id, after)


def _recover(sessions: sessionmaker[Session]) -> None:
    """Notice a dead worker even when no other worker is running."""
    with sessions.begin() as db:
        recover(db, datetime.now(timezone.utc))


@router.post("/runs/{run_id}/cancel", status_code=202)
def cancel_run(run_id: str, user: Invited, db: Db) -> None:
    request_cancel(db, user.id, parse_id(run_id), datetime.now(timezone.utc))
    db.commit()
