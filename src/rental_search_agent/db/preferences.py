"""What someone's new searches start with. The budget is kept apart for renting and buying."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from rental_search_agent.api.views import no_criteria
from rental_search_agent.db.models import Preferences

# What each field is called when it is said that a default was filled.
_NAMES = {
    "cities": "cities",
    "budget_max": "budget",
    "min_bedrooms": "bedrooms",
    "max_bedrooms": "bedrooms",
    "min_bathrooms": "bathrooms",
    "min_sqft": "size",
    "require_den": "den",
    "proximity_preferences": "trips",
    "preferred_directions": "facing",
    "qualitative_preferences": "wishes",
}
_EMPTY = (None, "", [], False)


def preferences_of(db: Session, user_id: UUID) -> Preferences:
    """Someone's row, held until the transaction ends. Made when there is none."""
    db.execute(insert(Preferences).values(user_id=user_id, budgets={}).on_conflict_do_nothing())
    return db.scalar(
        select(Preferences)
        .where(Preferences.user_id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def fill_empty(db: Session, user_id: UUID, before: Mapping[str, Any], after: Mapping[str, Any]) -> list[str]:
    """Save what the chat changed as defaults, where there were none. Gives the names of those."""
    said = {name: after[name] for name in _NAMES if after[name] != before[name] and after[name] not in _EMPTY}
    if not said:
        return []
    row = preferences_of(db, user_id)
    nothing = {**no_criteria().model_dump(exclude={"budget_max"}), "listing_type": after["listing_type"]}
    defaults, budgets = dict(row.defaults or nothing), dict(row.budgets)
    filled = []
    for name, value in said.items():
        where, key = (budgets, after["listing_type"]) if name == "budget_max" else (defaults, name)
        if where.get(key) in _EMPTY:
            where[key] = value
            filled.append(_NAMES[name])
    if filled:
        row.defaults, row.budgets = defaults, budgets
    return list(dict.fromkeys(filled))
