"""Signing in and out, and asking to be invited."""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping

from authlib.integrations.starlette_client import OAuth
from fastapi import APIRouter, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import RedirectResponse

from rental_search_agent.api.deps import Db, ProblemError, Settings, SignedIn, session_cookie
from rental_search_agent.api.schemas import AccessAnswer, DevSignIn, Me
from rental_search_agent.db.access import SESSION_DAYS, access_for, request_access, sign_in, sign_out
from rental_search_agent.db.preferences import look_of
from rental_search_agent.service_settings import ServiceSettings

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api")
dev_router = APIRouter(prefix="/api")

CALLBACK = "/api/auth/google/callback"
_OUR_PAGE = re.compile(r"/(?:account|search(?:[/?][^\\\x00-\x20]*)?)")


def google_client(settings: ServiceSettings):
    return OAuth().register(
        "google",
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        # Or Google signs the same account straight back in, and nobody could change to another.
        authorize_params={"prompt": "select_account"},
        client_kwargs={"scope": "openid email profile", "code_challenge_method": "S256"},
    )


def safe_next(raw: str | None) -> str:
    """Where to go after signing in. Only ever a page of ours."""
    return raw if raw and _OUR_PAGE.fullmatch(raw) else "/search"


# The pages read and write these themselves, in web/src/lib/workspace-state.ts.
_LOOK = {"view": "hs_view", "pin_label": "hs_pins"}


def _start_session(response: Response, settings: ServiceSettings, token: str, look: Mapping[str, str]) -> None:
    """``look`` is how this person likes to see things, so that a new device opens the same way."""
    for name, value in look.items():
        response.set_cookie(_LOOK[name], value, max_age=31536000, secure=settings.app_env != "local", samesite="lax")
    response.set_cookie(
        session_cookie(settings),
        token,
        max_age=SESSION_DAYS * 86400,
        httponly=True,
        secure=settings.app_env != "local",
        samesite="lax",
    )


def forget_session(response: Response, settings: ServiceSettings) -> None:
    response.delete_cookie(session_cookie(settings), secure=settings.app_env != "local", httponly=True, samesite="lax")


@router.get("/auth/google", include_in_schema=False)
async def to_google(request: Request, settings: Settings, next: str | None = None):
    if not (settings.google_client_id and settings.google_client_secret):
        raise ProblemError(503, "sign_in_unavailable")
    request.session["next"] = safe_next(next)
    try:
        # Our own address, never one taken from the request.
        return await request.app.state.google.authorize_redirect(request, settings.public_origin + CALLBACK)
    except Exception as e:
        logger.warning("Could not start Google sign-in: %s", type(e).__name__)
        return RedirectResponse(settings.public_origin + "/?problem=sign_in")


@router.get("/auth/google/callback", include_in_schema=False)
async def from_google(request: Request, settings: Settings):
    try:
        claims = (await request.app.state.google.authorize_access_token(request))["userinfo"]
    except Exception as e:
        # The message can hold codes and tokens.
        logger.warning("Google sign-in failed: %s", type(e).__name__)
        return RedirectResponse(settings.public_origin + "/?problem=sign_in")
    if claims.get("email_verified") is not True:
        return RedirectResponse(settings.public_origin + "/?problem=email_unverified")

    def save() -> tuple[str, dict[str, str]]:
        with request.app.state.sessions.begin() as db:
            token = sign_in(
                db,
                sub=claims["sub"],
                email=claims["email"],
                name=claims.get("name") or "",
                picture_url=claims.get("picture") or "",
            )
            return token, look_of(db, claims["sub"])

    token, look = await run_in_threadpool(save)
    response = RedirectResponse(settings.public_origin + safe_next(request.session.pop("next", None)))
    _start_session(response, settings, token, look)
    return response


@dev_router.post("/auth/dev", status_code=204)
def local_sign_in(body: DevSignIn, response: Response, db: Db, settings: Settings) -> None:
    """Sign in with any email. Exists only on a developer's own computer."""
    sub = f"dev:{body.email.lower()}"
    token, look = sign_in(db, sub=sub, email=body.email), look_of(db, sub)
    db.commit()
    _start_session(response, settings, token, look)


@router.post("/auth/sign-out", status_code=204)
def end_session(request: Request, response: Response, db: Db, settings: Settings) -> None:
    if token := request.cookies.get(session_cookie(settings)):
        sign_out(db, token)
        db.commit()
    forget_session(response, settings)


@router.get("/me")
def me(user: SignedIn, db: Db, settings: Settings) -> Me:
    access = access_for(db, user.email, settings.signup_mode)
    return Me(email=user.email, name=user.name, picture_url=user.picture_url, access=access)


@router.post("/access-request")
def ask_for_access(user: SignedIn, db: Db) -> AccessAnswer:
    access = request_access(db, user.email)
    db.commit()
    return AccessAnswer(access=access)
