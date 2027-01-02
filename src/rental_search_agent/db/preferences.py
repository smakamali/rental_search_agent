"""What someone's new searches start with. The budget is kept apart for renting and buying."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from rental_search_agent.api.schemas import Criteria
from rental_search_agent.api.views import no_criteria
from rental_search_agent.db.models import Preferences, User
from rental_search_agent.preference_resolution import stored_prefs_to_effective
from rental_search_agent.search_regions import resolve_search_location_input
from rental_search_agent.workflows.chat_criteria import fit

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


def defaults_of(db: Session, user_id: UUID) -> tuple[Criteria | None, dict[str, float | None]]:
    """What a new search starts with, and the budget for either kind of listing."""
    row = db.get(Preferences, user_id)
    budgets = {kind: row and row.budgets.get(kind) for kind in ("for_rent", "for_sale")}
    if row is None or row.defaults is None:
        return None, budgets
    return Criteria.model_validate({**row.defaults, "budget_max": budgets[row.defaults["listing_type"]]}), budgets


def save_defaults(db: Session, user_id: UUID, criteria: Criteria) -> None:
    row = preferences_of(db, user_id)
    row.defaults = criteria.model_dump(exclude={"budget_max"})
    row.budgets = {**row.budgets, criteria.listing_type: criteria.budget_max}


def clear_defaults(db: Session, user_id: UUID) -> None:
    db.execute(update(Preferences).where(Preferences.user_id == user_id).values(defaults=None, budgets={}))


def look_of(db: Session, google_sub: str) -> dict[str, str]:
    """The view and the pin labels someone chose, where they did."""
    chosen = select(Preferences.view, Preferences.pin_label).join(User).where(User.google_sub == google_sub)
    row = db.execute(chosen).one_or_none()
    return {name: value for name, value in row._mapping.items() if value} if row else {}


def import_defaults(db: Session, google_sub: str, email: str, name: str, prefs: Mapping[str, Any]) -> bool:
    """Bring over what someone saved in Streamlit, unless they have defaults here already."""
    criteria = no_criteria().model_dump()
    wanted = stored_prefs_to_effective(prefs)
    places = resolve_search_location_input(wanted.location or "")
    wishes = {**wanted.model_dump(), "cities": [places] if isinstance(places, str) else places}
    for field in criteria:
        if wishes[field] not in _EMPTY + ([""],):
            fit(criteria, **{field: wishes[field]})
    if criteria == no_criteria().model_dump():
        return False
    person = insert(User).values(google_sub=google_sub, email=email.lower(), name=name)
    db.execute(person.on_conflict_do_nothing(index_elements=["google_sub"]))
    user_id = db.scalar(select(User.id).where(User.google_sub == google_sub))
    row = preferences_of(db, user_id)
    if row.defaults is not None or row.budgets:
        return False
    save_defaults(db, user_id, Criteria.model_validate(criteria))
    row.budgets = {kind: budget for kind, budget in row.budgets.items() if budget is not None}
    return True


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
