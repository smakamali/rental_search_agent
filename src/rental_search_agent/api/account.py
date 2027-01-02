"""Someone's account: what new searches start with, what was used today, and deleting it all."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Response

from rental_search_agent.api.auth import forget_session
from rental_search_agent.api.deps import Db, Invited, Settings, SignedIn
from rental_search_agent.api.schemas import Account, Look, RequestedCriteria, Usage
from rental_search_agent.db import preferences
from rental_search_agent.db.access import delete_account
from rental_search_agent.db.limits import usage_today

router = APIRouter(prefix="/api/account")


@router.get("")
def get_account(user: SignedIn, db: Db, settings: Settings) -> Account:
    used = usage_today(db, settings, user.id, datetime.now(timezone.utc))
    return Account(
        email=user.email,
        name=user.name,
        defaults=preferences.defaults_of(db, user.id)[0],
        usage=[Usage(kind=use.kind, used=use.used, limit=use.limit) for use in used],
    )


@router.put("/defaults", status_code=204)
def save_defaults(body: RequestedCriteria, user: Invited, db: Db) -> None:
    preferences.save_defaults(db, user.id, body)
    db.commit()


@router.delete("/defaults", status_code=204)
def clear_defaults(user: SignedIn, db: Db) -> None:
    preferences.clear_defaults(db, user.id)
    db.commit()


@router.patch("/look", status_code=204)
def change_look(body: Look, user: Invited, db: Db) -> None:
    """Remembered for the next device. This one has its cookies."""
    row = preferences.preferences_of(db, user.id)
    for name, value in body.model_dump(exclude_none=True).items():
        setattr(row, name, value)
    db.commit()


@router.delete("", status_code=204)
def remove_account(response: Response, user: SignedIn, db: Db, settings: Settings) -> None:
    delete_account(db, user.id, datetime.now(timezone.utc))
    db.commit()
    forget_session(response, settings)
