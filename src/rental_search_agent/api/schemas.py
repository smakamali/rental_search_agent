"""Everything sent to or from the browser."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, Field, StringConstraints, model_validator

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
_Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80), AfterValidator(clean_json)]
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
    fresh: bool = Field(default=False, description="Get new listings even when the criteria are the same.")


class Message(BaseModel):
    """Something for the assistant: words, or what was chosen from its question."""

    base_version: int
    text: Annotated[_Text, Field(max_length=2000)] | None = None
    selected: list[_Text] | None = Field(default=None, max_length=100)
    question_id: str | None = Field(default=None, description="The question this answers.")

    @model_validator(mode="after")
    def _says_one_thing(self) -> Message:
        self.text = (self.text or "").strip() or None
        if bool(self.text) == bool(self.selected) or (self.selected and not self.question_id):
            raise ValueError("either words or choices")
        return self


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


class Highlight(BaseModel):
    title: str
    body: str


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
    highlights: list[Highlight] = Field(description="What speaks for it, from the criteria it meets.")


class Summary(BaseModel):
    """Written by the model."""

    text: str
    matches: list[str]
    gaps: list[str]


class SummaryAnswer(BaseModel):
    summary: Summary | None
    run_id: UUID | None = Field(description="The run that is writing it.")


class TripRequest(BaseModel):
    trip: str = Field(max_length=600, description='A key of ``Home.proximity``: "place|mode".')


class RoutePart(BaseModel):
    mode: Literal["walk", "transit", "drive", "wait"]
    minutes: int
    line: str | None
    from_stop: str | None
    to_stop: str | None
    path: list[str] = Field(description="Encoded polylines, one after the other.")


class Route(BaseModel):
    minutes: int
    parts: list[RoutePart]


class ActiveRun(BaseModel):
    id: UUID
    action: Literal["search", "rerank", "chat"]
    message: str | None = Field(description="What was sent to the assistant.")


class ChatItem(BaseModel):
    """One thing in the conversation. A note says what the assistant changed in the search."""

    id: str
    kind: Literal["user", "assistant", "question", "note"]
    text: str
    choices: list[str] = []
    multiple: bool = False
    answer: list[str] | None = Field(default=None, description="Null while a question waits.")


class SearchView(BaseModel):
    id: UUID
    title: str | None
    saved: bool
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
    searched_at: datetime | None = Field(description="When these homes were fetched.")
    narrowed: list[str] = Field(description="What the assistant narrowed the homes by that the criteria do not say.")
    conversation: list[ChatItem]
    unsent: str | None = Field(description="A message that got no answer, to put back in the input.")
    defaults: Criteria | None = Field(description="What a search that was never run starts with.")
    budgets: dict[ListingType, float | None] = Field(description="The default budget for renting and for buying.")


class SearchSummary(BaseModel):
    id: UUID
    title: str | None
    saved: bool
    criteria: Criteria
    home_count: int | None
    expired: bool
    updated_at: datetime


class Usage(BaseModel):
    kind: Literal["city_search", "ranking", "chat_message", "summary", "route"]
    used: int
    limit: int


class Account(BaseModel):
    email: str
    name: str
    defaults: Criteria | None
    usage: list[Usage] = Field(description="Since midnight.")


class Look(BaseModel):
    """How someone likes to see their homes."""

    view: Literal["map", "scorecard"] | None = None
    pin_label: Literal["rank", "price", "match"] | None = None


class SearchChange(BaseModel):
    title: _Name | None = None
    saved: bool | None = None

    @model_validator(mode="after")
    def _changes_something(self) -> SearchChange:
        if self.title is None and self.saved is None:
            raise ValueError("nothing to change")
        return self


class NewSearch(BaseModel):
    id: UUID


class RegionCity(BaseModel):
    label: str
    search_location: str


class Region(BaseModel):
    name: str
    cities: list[RegionCity]
