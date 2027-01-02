"""Everything sent to or from the browser."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class Problem(BaseModel):
    """The body of every answer that is not a success. The screens turn ``code`` into words."""

    code: str
    run_id: str | None = None
    scope: Literal["user", "app"] | None = None
    needed: int | None = None
    left: int | None = None


class Health(BaseModel):
    dev_sign_in: bool


class AccessAnswer(BaseModel):
    access: Literal["invited", "requested", "none", "revoked"]


class Me(AccessAnswer):
    email: str
    name: str
    picture_url: str


class DevSignIn(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)


# --- Searches. Names follow ``models.Listing``. ---

ListingType = Literal["for_rent", "for_sale"]


class Criteria(BaseModel):
    """What someone is looking for. Nothing is optional, so a forgotten field is an error."""

    listing_type: ListingType
    cities: list[str]
    budget_max: float | None
    min_bedrooms: int | None
    max_bedrooms: int | None
    min_bathrooms: float | None
    min_sqft: float | None
    require_den: bool
    proximity_preferences: str
    preferred_directions: list[str]
    qualitative_preferences: str


class Trip(BaseModel):
    distance_km: float | None
    duration_min: float | None


class ChecklistItem(BaseModel):
    id: str
    name: str
    status: Literal["met", "partial", "unmet", "unknown"]
    group: Literal["structural", "proximity", "amenity", "direction"]
    observed: str | None
    required: str | None
    comparator: str | None
    detail: str | None


class ScoreComponents(BaseModel):
    structural: float | None
    proximity: float | None
    amenity: float | None
    direction: float | None
    semantic: float | None


class ScoreBreakdown(BaseModel):
    components: ScoreComponents
    checklist: list[ChecklistItem]


class Home(BaseModel):
    """One home. Only what the screens show: agent names and phone numbers stay here."""

    id: str
    rank: int
    match_pct: int | None = Field(description="The overall score as shown everywhere, rounded here and nowhere else.")
    listing_type: ListingType
    address: str
    postal_code: str | None
    price: float | None
    url: str
    photo_url: str | None
    bedrooms: int
    bedrooms_display: str | None
    bathrooms: float | None
    sqft: float | None
    description: str | None
    latitude: float | None
    longitude: float | None
    house_category: str | None
    ownership_category: str | None
    lot_size: str | None
    parking_spaces: int | None
    listing_age_hours: float | None
    brokerage_name: str | None
    proximity: dict[str, Trip | None] | None = Field(description='Keyed by "place|mode".')
    score_breakdown: ScoreBreakdown | None


class ActiveRun(BaseModel):
    id: UUID
    action: Literal["search", "rerank"]


class SearchView(BaseModel):
    id: UUID
    version: int
    criteria: Criteria = Field(description="What the homes were searched with.")
    fetch_fields: list[str] = Field(description="Criteria that need new listings when they change.")
    homes: list[Home] | None = Field(description="Null before the first search, empty when nothing matched.")
    warnings: list[str]
    needs: Literal["ranking", "trips"] | None = Field(description="Why the homes should be ranked again.")
    can_rerank: bool = Field(description="False when any change needs new listings.")
    expired: bool
    active_run: ActiveRun | None


class SearchSummary(BaseModel):
    id: UUID
    criteria: Criteria
    home_count: int | None
    expired: bool
    updated_at: datetime


class NewSearch(BaseModel):
    id: UUID


class RegionCity(BaseModel):
    label: str
    search_location: str


class Region(BaseModel):
    name: str
    cities: list[RegionCity]
