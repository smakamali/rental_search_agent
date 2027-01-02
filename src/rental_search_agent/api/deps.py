"""What routes share: the database, who is asking, and how problems are reported."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from rental_search_agent.db.access import access_for, user_for_token
from rental_search_agent.db.models import User
from rental_search_agent.service_settings import ServiceSettings


class ProblemError(Exception):
    def __init__(self, status: int, code: str, **details: object) -> None:
        super().__init__(code)
        self.status, self.code, self.details = status, code, details


def session_cookie(settings: ServiceSettings) -> str:
    # Browsers accept the __Host- name only from https, for this exact host.
    return "hs_session" if settings.app_env == "local" else "__Host-hs_session"


def get_settings(request: Request) -> ServiceSettings:
    return request.app.state.settings


def get_db(request: Request) -> Iterator[Session]:
    """A session for one request. Routes commit what they change."""
    with request.app.state.sessions() as db:
        yield db


Settings = Annotated[ServiceSettings, Depends(get_settings)]
Db = Annotated[Session, Depends(get_db)]


def signed_in_user(request: Request, db: Db, settings: Settings) -> User:
    token = request.cookies.get(session_cookie(settings))
    user = user_for_token(db, token) if token else None
    if user is None:
        raise ProblemError(401, "signed_out")
    return user


SignedIn = Annotated[User, Depends(signed_in_user)]


def invited_user(user: SignedIn, db: Db, settings: Settings) -> User:
    if access_for(db, user.email, settings.signup_mode) != "invited":
        raise ProblemError(403, "not_invited")
    return user


Invited = Annotated[User, Depends(invited_user)]
