"""Who someone is, and whether they may use the app."""

from __future__ import annotations

import re
import secrets
from datetime import datetime, timedelta
from hashlib import sha256
from typing import Literal
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from rental_search_agent.db.models import AuthSession, Invite, Search, User
from rental_search_agent.db.runs import delete_search

Access = Literal["invited", "requested", "none", "revoked"]
SESSION_DAYS = 30
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_DOMAIN = re.compile(r"[^@\s]+\.[^@\s]+")


def parse_entry(text: str) -> tuple[str, str]:
    """``a@x.com`` or ``@x.com`` as (kind, value)."""
    value = text.strip().lower()
    if value.startswith("@") and _DOMAIN.fullmatch(value[1:]):
        return "domain", value[1:]
    if _EMAIL.fullmatch(value):
        return "email", value
    raise ValueError(f"{text!r} is not an email address, or a domain such as @example.com.")


def access_for(db: Session, email: str, signup_mode: str) -> Access:
    """What someone's own invite says comes first, then their domain's."""
    email = email.lower()
    domain = email.rpartition("@")[2]
    rows = db.execute(
        select(Invite.kind, Invite.status).where(
            ((Invite.kind == "email") & (Invite.value == email))
            | ((Invite.kind == "domain") & (Invite.value == domain))
        )
    )
    status = {kind: status for kind, status in rows}
    if status.get("email") == "revoked":
        return "revoked"
    if signup_mode == "public" or "active" in status.values():
        return "invited"
    return "requested" if status.get("email") == "requested" else "none"


def request_access(db: Session, email: str) -> Access:
    """Ask to be let in. An earlier answer stands."""
    db.execute(
        insert(Invite)
        .values(kind="email", value=email.lower(), status="requested", added_by="request")
        .on_conflict_do_nothing()
    )
    return access_for(db, email, "invite")


def set_invite(db: Session, kind: str, value: str, status: str, added_by: str) -> None:
    db.execute(
        insert(Invite)
        .values(kind=kind, value=value, status=status, added_by=added_by)
        .on_conflict_do_update(
            index_elements=["kind", "value"],
            set_={"status": status, "added_by": added_by, "updated_at": func.now()},
        )
    )


def sign_in(db: Session, *, sub: str, email: str, name: str = "", picture_url: str = "") -> str:
    """Start a session and return its token, which is stored only as a hash."""
    details = {"email": email.lower(), "name": name, "picture_url": picture_url}
    user_id = db.scalar(
        insert(User)
        .values(google_sub=sub, **details)
        .on_conflict_do_update(index_elements=["google_sub"], set_={**details, "last_seen_at": func.now()})
        .returning(User.id)
    )
    token = secrets.token_urlsafe(32)
    expires = func.now() + timedelta(days=SESSION_DAYS)
    db.add(AuthSession(token_hash=_hash(token), user_id=user_id, expires_at=expires))
    return token


def delete_account(db: Session, user_id: UUID, now: datetime) -> None:
    """Delete someone and all that is theirs. Their use stays, without them, and so does their invite."""
    searches = select(Search.id).where(Search.user_id == user_id).order_by(Search.id)
    for search_id in db.scalars(searches).all():
        delete_search(db, user_id, search_id, now)
    db.flush()
    db.execute(delete(User).where(User.id == user_id))


def user_for_token(db: Session, token: str) -> User | None:
    return db.scalar(
        select(User)
        .join(AuthSession, AuthSession.user_id == User.id)
        .where(AuthSession.token_hash == _hash(token), AuthSession.expires_at > func.now())
    )


def sign_out(db: Session, token: str) -> None:
    db.execute(delete(AuthSession).where(AuthSession.token_hash == _hash(token)))


def _hash(token: str) -> bytes:
    return sha256(token.encode()).digest()
