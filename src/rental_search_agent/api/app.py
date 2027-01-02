"""Puts the service together."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException
from starlette.middleware.sessions import SessionMiddleware
from starlette.types import ASGIApp, Receive, Scope, Send

from rental_search_agent.api import account, auth, events, export, listings, searches
from rental_search_agent.api.deps import Db, ProblemError, Settings
from rental_search_agent.api.schemas import Health, Problem
from rental_search_agent.backends import get_search_backend
from rental_search_agent.db.engine import make_engine, make_sessions
from rental_search_agent.db.limits import LimitReached
from rental_search_agent.db.runs import Busy, NotReady, Paused, Stale
from rental_search_agent.db.searches import NotFound
from rental_search_agent.service_settings import ServiceSettings, check_startup

logger = logging.getLogger(__name__)
_READS = {"GET", "HEAD", "OPTIONS"}


def create_app(settings: ServiceSettings, engine: Engine | None = None) -> FastAPI:
    check_startup(settings, get_search_backend().permissions)
    app = FastAPI(
        title="Home search",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        responses={"default": {"model": Problem, "description": "A problem"}},
    )
    app.state.settings = settings
    app.state.sessions = make_sessions(engine or make_engine(settings))
    app.state.google = auth.google_client(settings)

    # Holds only the sign-in under way, and only for the sign-in pages.
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.session_secret,
        session_cookie="hs_signin",
        path="/api/auth",
        max_age=600,
        https_only=settings.app_env != "local",
    )
    app.add_middleware(OnlyOurOrigin, origin=settings.public_origin)

    app.add_exception_handler(ProblemError, _problem)
    app.add_exception_handler(NotFound, lambda _r, _e: _answer(404, "not_found"))
    app.add_exception_handler(Stale, lambda _r, _e: _answer(409, "stale"))
    app.add_exception_handler(Busy, lambda _r, e: _answer(409, "busy", run_id=str(e.run_id)))
    app.add_exception_handler(NotReady, lambda _r, _e: _answer(422, "not_ready"))
    app.add_exception_handler(Paused, lambda _r, _e: _answer(503, "paused"))
    app.add_exception_handler(
        LimitReached,
        lambda _r, e: _answer(429, "limit_reached", scope=e.scope, needed=e.needed, left=e.left),
    )
    app.add_exception_handler(RequestValidationError, lambda _r, _e: _answer(422, "invalid"))
    app.add_exception_handler(HTTPException, _http_error)
    app.add_exception_handler(Exception, _unexpected)

    app.include_router(auth.router)
    app.include_router(account.router)
    app.include_router(searches.router)
    app.include_router(listings.router)
    app.include_router(export.router)
    app.include_router(events.router)
    if settings.dev_sign_in:
        app.include_router(auth.dev_router)
    app.add_api_route("/api/health", health, methods=["GET"])
    return app


def health(db: Db, settings: Settings) -> Health:
    try:
        db.execute(text("select 1"))
    except SQLAlchemyError as e:
        raise ProblemError(503, "unavailable") from e
    return Health(
        dev_sign_in=settings.dev_sign_in,
        google_sign_in=bool(settings.google_client_id and settings.google_client_secret),
    )


class OnlyOurOrigin:
    """Refuses a change asked for by another site. Plain ASGI, so that streams are left alone."""

    def __init__(self, app: ASGIApp, origin: str) -> None:
        self._app, self._origin = app, origin.encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] not in _READS:
            origins = [value for name, value in scope["headers"] if name == b"origin"]
            if origins != [self._origin]:
                await _answer(403, "bad_origin")(scope, receive, send)
                return
        await self._app(scope, receive, send)


def _answer(status: int, code: str, **details: object) -> JSONResponse:
    return JSONResponse(Problem(code=code, **details).model_dump(exclude_none=True), status)


def _problem(_request: Request, error: ProblemError) -> JSONResponse:
    return _answer(error.status, error.code, **error.details)


def _http_error(_request: Request, error: HTTPException) -> JSONResponse:
    return _answer(error.status_code, "not_found" if error.status_code == 404 else "invalid")


def _unexpected(request: Request, error: Exception) -> JSONResponse:
    # The server logs the error itself.
    logger.error("Request failed: %s %s", request.method, request.url.path)
    return _answer(500, "internal")
