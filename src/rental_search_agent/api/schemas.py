"""Everything sent to or from the browser."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, Field

from rental_search_agent.db.state_codec import clean_json
from rental_search_agent.models import MAX_SEARCH_LOCATION_CHARS, MAX_SEARCH_LOCATIONS


class Problem(BaseModel):
    """The body of every answer that is not a success. The screens turn ``code`` into words."""

    code: str
    run_id: str | None = None
    scope: Literal["user", "app"] | None = None
    needed: int | None = None
    left: int | None = None


class Health(BaseModel):
    dev_sign_in: bool
    google_sign_in: bool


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


_Text = Annotated[str, AfterValidator(clean_json)]
_City = Annotated[_Text, Field(max_length=MAX_SEARCH_LOCATION_CHARS, pattern=r"^[^;]*[^;\s][^;]*$")]
_Wish = Annotated[_Text, Field(max_length=500)]  # longer costs more to read
_Money = Annotated[float, Field(ge=0, le=1e9, allow_inf_nan=False)]
_Rooms = Annotated[int, Field(ge=0, le=100)]


class RequestedCriteria(Criteria):
    """The same, with bounds on what may be asked for."""

    cities: list[_City] = Field(max_length=MAX_SEARCH_LOCATIONS)
    budget_max: _Money | None
    min_bedrooms: _Rooms | None
    max_bedrooms: _Rooms | None
    min_bathrooms: Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)] | None
    min_sqft: _Money | None
    proximity_preferences: _Wish
    preferred_directions: list[Annotated[_Text, Field(max_length=20)]] = Field(max_length=8)
    qualitative_preferences: _Wish


class RunRequest(BaseModel):
    action: Literal["search", "rerank"] = Field(description="What the button said. Refused when it needs the other.")
    criteria: RequestedCriteria
    base_version: int = Field(description="The version of the search that the browser was showing.")


class NewRun(BaseModel):
    run_id: UUID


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
    asked: Criteria | None = Field(description="What was asked for last, when the homes do not answer it yet.")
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
