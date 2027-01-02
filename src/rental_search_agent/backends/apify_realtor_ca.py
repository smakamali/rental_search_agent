"""Apify Realtor.ca backend: igolaizola/realtor-canada-scraper-ppe → Listing."""

from __future__ import annotations

import logging
import os
import re
import time
from datetime import timedelta
from typing import Any, Optional
from urllib.parse import urlparse

from rental_search_agent.backends.base import SourcePermissions
from rental_search_agent.backends.common import (
    _coerce_float,
    _coerce_int,
    _format_price_display,
    _parse_sqft,
    post_filter_listings,
)
from rental_search_agent.backends.errors import SearchBackendError
from rental_search_agent.logging_config import format_run_id_suffix, log_stage
from rental_search_agent.models import Listing, RentalSearchFilters, RentalSearchResponse

logger = logging.getLogger(__name__)

DEFAULT_ACTOR_ID = "igolaizola/realtor-canada-scraper-ppe"
DEFAULT_MAX_ITEMS = 100
# Realtor.ca leaves PublicRemarks empty on search results; the actor only fills
# listing descriptions when fetchDetails is on (extra request + PPE event each).
DEFAULT_FETCH_DETAILS = True
# Extra attempts after the first for transient Apify run failures / timeouts.
DEFAULT_MAX_RETRIES = 2
DEFAULT_RETRY_BASE_SECONDS = 1.0
# Bound how long we wait for the Apify actor run to finish; without this the
# apify-client SDK waits indefinitely, which would hang the whole agent turn.
ACTOR_CALL_WAIT_DURATION = timedelta(minutes=2)
# fetchDetails does one extra request per listing, so the run needs more time.
ACTOR_CALL_WAIT_DURATION_WITH_DETAILS = timedelta(minutes=8)
_IN_FLIGHT_STATUSES = frozenset({"RUNNING", "READY", "TIMING-OUT", "ABORTING"})
_MSG_UNAVAILABLE = "The rental search is temporarily unavailable."
_MSG_TOO_SLOW = (
    "The property search is taking longer than expected. Please try again in a moment."
)


class _TransientApifyError(Exception):
    """Internal: retryable Apify failure. Carries the user-facing SearchBackendError message."""

    def __init__(self, user_message: str, *, detail: str = "") -> None:
        self.user_message = user_message
        self.detail = detail
        super().__init__(detail or user_message)


# Only trust absolute listing URLs on these hosts; anything else from the (third-party,
# scraped) dataset falls back to an MLS-based realtor.ca URL to avoid propagating
# attacker-controlled off-site links into the UI/calendar.
_ALLOWED_URL_HOSTS = {"realtor.ca", "www.realtor.ca"}
# photo_url is rendered as a raw <img src=...> in the UI (to make it clickable), so it
# gets the same third-party-data host allowlist treatment as _ALLOWED_URL_HOSTS above,
# restricted to Realtor.ca's own image CDN.
_ALLOWED_PHOTO_HOSTS = {"cdn.realtor.ca"}


def _call_actor(actor_client: Any, run_input: dict[str, Any], wait: timedelta) -> Any:
    """Start an Apify actor run and wait for it to finish.

    apify-client's Actor.call() signature changed across major versions
    (wait_duration: timedelta on >= 3.0 vs wait_secs: int on < 3.0), and which major
    version gets installed depends on the host's Python version (>= 3.0 requires
    Python >= 3.11, so Python 3.10 envs resolve to a 2.x release). Try the new-style
    kwarg first and fall back to the old one so this works with either.
    """
    try:
        return actor_client.call(run_input=run_input, wait_duration=wait)
    except TypeError:
        return actor_client.call(run_input=run_input, wait_secs=int(wait.total_seconds()))


_RELATIVE_AGE_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(minute|hour|day|week|month|year)s?\s*ago", re.IGNORECASE
)
_HOURS_PER_UNIT = {
    "minute": 1 / 60,
    "hour": 1.0,
    "day": 24.0,
    "week": 24.0 * 7,
    "month": 24.0 * 30.44,
    "year": 24.0 * 365.25,
}


def _parse_relative_age_hours(text: Optional[str]) -> Optional[float]:
    """Parse a relative-time string like '18 hours ago' or '2 days ago' into hours.

    The actor reports listing freshness as this kind of human-normalized text (not a
    real timestamp), so this is an approximation good enough for "roughly how new is
    this listing" display/sorting, not precise scheduling.
    """
    if not text:
        return None
    match = _RELATIVE_AGE_RE.search(str(text))
    if not match:
        return None
    try:
        quantity = float(match.group(1))
    except ValueError:
        return None
    hours_per_unit = _HOURS_PER_UNIT.get(match.group(2).lower())
    if hours_per_unit is None:
        return None
    return round(quantity * hours_per_unit, 1)


# The actor reports a den by joining it onto the bedroom count as e.g. "1 + 1" or "2 + 1"
# (primary bedrooms + den), rather than a separate structured field — confirmed live: the
# same "N + M" notation realtor.ca itself shows as "Bedrooms Above Grade: N" / "Below Grade:
# M". Naively coercing a string like "1 + 1" straight to int (stripping non-digit chars)
# silently mangles it to 11 bedrooms, so this must be parsed before any numeric coercion.
_DEN_BEDROOMS_RE = re.compile(r"^\s*(\d+)\s*\+\s*(\d+)\s*$")


def _parse_bedrooms(raw: Any) -> tuple[int, int]:
    """Parse the actor's raw Bedrooms value into (bedrooms, den_count).

    bedrooms is the PRIMARY bedroom count only — a den is a flex room, not a real bedroom,
    and must not inflate the numeric count used for display-sort/filtering by bedrooms.
    den_count is the extra "+N" room count reported alongside it (typically 1), or 0 when
    the source just reports a plain number with no den.
    """
    text = str(raw or "").strip()
    match = _DEN_BEDROOMS_RE.match(text)
    if match:
        return int(match.group(1)), int(match.group(2))
    return _coerce_int(raw, default=0), 0


def _env_bool(name: str, default: bool) -> bool:
    raw = (os.environ.get(name) or "").strip().lower()
    if not raw:
        return default
    if raw in ("1", "true", "yes", "on"):
        return True
    if raw in ("0", "false", "no", "off"):
        return False
    return default


def _env_int(name: str, default: int) -> int:
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _retry_delays(max_retries: int, base: float) -> list[float]:
    """Delays before attempts 2..N (empty when max_retries == 0)."""
    if max_retries <= 0 or base < 0:
        return []
    return [base * (2**i) for i in range(max_retries)]


def _map_dataset_items(items: list[Any], listing_type: str) -> list[Listing]:
    """Map dataset rows to Listing; skip bad rows with a warning instead of aborting."""
    listings: list[Listing] = []
    skipped_non_dict = 0
    for item in items:
        if not isinstance(item, dict):
            skipped_non_dict += 1
            continue
        try:
            listings.append(item_to_listing(item, listing_type))
        except Exception as e:
            mls = item.get("MlsNumber") or item.get("Id") or "?"
            logger.warning(
                "Skipping Apify dataset item (id=%s): %s: %s",
                mls,
                type(e).__name__,
                e,
            )
    if skipped_non_dict:
        logger.warning(
            "Skipped %d non-dict Apify dataset item(s)",
            skipped_non_dict,
        )
    return listings


def _warn_incomplete_fetch_details(listings: list[Listing]) -> None:
    """Log when fetchDetails was on but some listings still lack descriptions."""
    if not listings:
        return
    missing = sum(1 for lst in listings if not (lst.description or "").strip())
    if missing:
        logger.warning(
            "Apify fetchDetails incomplete: %d/%d listings missing description (run succeeded)",
            missing,
            len(listings),
        )


def _safe_run_input_summary(run_input: dict[str, Any]) -> str:
    """Compact filter summary for logs (never includes tokens/secrets)."""
    keys = (
        "location",
        "operation",
        "maxItems",
        "fetchDetails",
        "minBeds",
        "maxBeds",
        "minBathrooms",
        "maxBathrooms",
        "minPrice",
        "maxPrice",
        "minSquareFootage",
        "maxSquareFootage",
        "sortBy",
    )
    return " ".join(f"{k}={run_input.get(k)}" for k in keys if k in run_input)


def _nonempty_str(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _nested_dict(parent: dict[str, Any], key: str) -> dict[str, Any]:
    value = parent.get(key)
    return value if isinstance(value, dict) else {}


def _listing_description(item: dict[str, Any], prop: dict[str, Any]) -> Optional[str]:
    """Read the listing description from search fields or fetchDetails `_details`.

    Realtor.ca returns PublicRemarks as "" on search results. With fetchDetails
    the actor stores the full property-details payload (including remarks)
    under `_details`. Prefer a non-empty top-level value, then fall back.
    """
    details = _nested_dict(item, "_details")
    details_prop = _nested_dict(details, "Property")
    details_listing = _nested_dict(details, "Listing")
    for candidate in (
        item.get("PublicRemarks"),
        item.get("Description"),
        prop.get("PublicRemarks"),
        prop.get("Description"),
        details.get("PublicRemarks"),
        details.get("Description"),
        details_prop.get("PublicRemarks"),
        details_prop.get("Description"),
        details_listing.get("PublicRemarks"),
        details_listing.get("Description"),
    ):
        text = _nonempty_str(candidate)
        if text:
            return text
    return None


def _run_field(run: Any, snake_name: str, camel_name: str) -> Any:
    """Read a field off an Apify actor Run result.

    apify-client >= 3.0 returns a pydantic Run model (snake_case attributes);
    apify-client < 3.0 returns a plain dict (camelCase keys, per the Apify API).
    """
    if isinstance(run, dict):
        return run.get(camel_name)
    return getattr(run, snake_name, None)


def filters_to_run_input(
    filters: RentalSearchFilters,
    max_items: int,
    *,
    fetch_details: bool = DEFAULT_FETCH_DETAILS,
) -> dict[str, Any]:
    """Map RentalSearchFilters to igolaizola actor run_input."""
    listing_type = filters.listing_type or "for_rent"
    if listing_type not in ("for_rent", "for_sale"):
        raise SearchBackendError(
            "listing_type must be 'for_rent' or 'for_sale'. "
            "Choose rent or sale — combined searches are not supported yet."
        )
    operation = "rent" if listing_type == "for_rent" else "buy"
    run_input: dict[str, Any] = {
        "maxItems": max_items,
        "location": filters.location_list()[0],
        "operation": operation,
        "sortBy": "newest",
        "fetchDetails": fetch_details,
        "minBeds": filters.min_bedrooms,
        "maxBeds": 0,
        "minBathrooms": 0,
        "maxBathrooms": 0,
        "minPrice": 0,
        "maxPrice": 0,
        "minSquareFootage": 0,
        "maxSquareFootage": 0,
    }
    if filters.max_bedrooms is not None:
        run_input["maxBeds"] = filters.max_bedrooms
    if filters.min_bathrooms is not None:
        run_input["minBathrooms"] = filters.min_bathrooms
    if filters.max_bathrooms is not None:
        run_input["maxBathrooms"] = filters.max_bathrooms
    if filters.price_min is not None:
        run_input["minPrice"] = round(filters.price_min)
    if filters.price_max is not None:
        run_input["maxPrice"] = round(filters.price_max)
    if filters.min_sqft is not None:
        run_input["minSquareFootage"] = filters.min_sqft
    if filters.max_sqft is not None:
        run_input["maxSquareFootage"] = filters.max_sqft
    return run_input


def item_to_listing(item: dict[str, Any], listing_type: str) -> Listing:
    """Map one igolaizola / Realtor.ca-style dataset item to Listing."""
    prop = item.get("Property") if isinstance(item.get("Property"), dict) else {}
    building = item.get("Building") if isinstance(item.get("Building"), dict) else {}
    address_obj = prop.get("Address") if isinstance(prop.get("Address"), dict) else {}

    mls = str(item.get("MlsNumber") or item.get("Id") or "").strip()
    relative = item.get("RelativeURLEn") or item.get("URL") or ""
    raw_url = str(relative).strip()
    fallback_url = f"https://www.realtor.ca/listing/{mls}" if mls else "https://www.realtor.ca"
    if raw_url.startswith("/"):
        url = "https://www.realtor.ca" + raw_url
    elif raw_url.startswith("http://") or raw_url.startswith("https://"):
        host = (urlparse(raw_url).hostname or "").lower()
        # Only trust absolute URLs on realtor.ca; the actor dataset is third-party
        # scraped data and shouldn't be able to inject arbitrary off-site links.
        url = raw_url if host in _ALLOWED_URL_HOSTS else fallback_url
    else:
        url = fallback_url

    # Address may be nested or a flat string on some payloads. PostalCode lives at the
    # item root (not under Property.Address) on real igolaizola payloads; check both.
    if address_obj:
        address_raw = (
            str(address_obj.get("AddressText") or address_obj.get("Text") or "").strip()
        )
        # Real payloads join street/city/province with "|" (e.g. "123 Main St|Vancouver,
        # British Columbia V6B1A1"); render as a normal comma-separated address.
        address = address_raw.replace("|", ", ") or "Address not provided"
        postal = str(address_obj.get("PostalCode") or item.get("PostalCode") or "").strip() or None
        lat = _coerce_float(address_obj.get("Latitude"))
        lon = _coerce_float(address_obj.get("Longitude"))
    else:
        address = str(item.get("Address") or prop.get("Address") or "").strip().replace("|", ", ") or "Address not provided"
        postal = str(item.get("PostalCode") or "").strip() or None
        lat = _coerce_float(item.get("Latitude") or prop.get("Latitude"))
        lon = _coerce_float(item.get("Longitude") or prop.get("Longitude"))

    # Rent listings use LeaseRent/LeaseRentUnformattedValue; sale listings use
    # Price/PriceUnformattedValue. Check the type-appropriate fields first, but fall
    # back to the other pair defensively in case the actor's payload shape varies.
    if listing_type == "for_rent":
        price_fields = ("LeaseRentUnformattedValue", "PriceUnformattedValue")
        price_raw_fields = ("LeaseRent", "Price")
    else:
        price_fields = ("PriceUnformattedValue", "LeaseRentUnformattedValue")
        price_raw_fields = ("Price", "LeaseRent")
    price_candidates: list[Optional[float]] = []
    for field in price_fields:
        price_candidates.append(_coerce_float(prop.get(field)))
        price_candidates.append(_coerce_float(item.get(field)))
    price = next((v for v in price_candidates if v is not None), 0.0)
    price_raw = next(
        (prop.get(field) or item.get(field) for field in price_raw_fields if prop.get(field) or item.get(field)),
        prop.get("ShortValue"),
    )
    price_display = _format_price_display(price_raw, price, listing_type)

    bedrooms, den_count = _parse_bedrooms(
        building.get("Bedrooms")
        or building.get("BedroomsTotal")
        or item.get("Bedrooms")
        or item.get("BedroomsTotal")
    )
    has_den = den_count > 0
    bedrooms_display = f"{bedrooms} + {den_count}" if has_den else None
    bathrooms = _coerce_float(
        building.get("BathroomTotal")
        or building.get("Bathrooms")
        or item.get("Bathrooms")
        or item.get("BathroomTotal")
    )
    sqft = _parse_sqft(
        building.get("SizeInterior")
        or building.get("InteriorSize")
        or item.get("SizeInterior")
        or item.get("sqft")
    )
    stories = _coerce_float(building.get("Stories") or item.get("Stories"))
    # Property.ParkingSpaceTotal/ParkingType are explicit structured fields on the actor
    # payload (not present on every listing, e.g. some condos have no dedicated parking).
    parking_spaces_val = _coerce_float(prop.get("ParkingSpaceTotal") or item.get("ParkingSpaceTotal"))
    parking_spaces = int(parking_spaces_val) if parking_spaces_val is not None else None
    parking_type = str(prop.get("ParkingType") or item.get("ParkingType") or "").strip() or None
    description_str = _listing_description(item, prop)
    title = (description_str[:200] if description_str else None) or (f"Listing {mls}" if mls else "Listing")

    house_category = (
        str(building.get("Type") or building.get("BuildingType") or item.get("BuildingType") or "").strip()
        or None
    )
    ownership = str(item.get("OwnershipType") or prop.get("OwnershipType") or "").strip() or None

    # Ammenities/AmmenitiesNearBy: fetched from the raw payload but never mapped onto
    # Listing previously, so this real (if often sparse) data was silently dropped.
    ammenities = str(building.get("Ammenities") or item.get("Ammenities") or "").strip() or None
    nearby_ammenities = str(prop.get("AmmenitiesNearBy") or item.get("AmmenitiesNearBy") or "").strip() or None

    # OpenHouse is a list of events; join multiple into one display string.
    open_house_events = item.get("OpenHouse")
    open_house = None
    if isinstance(open_house_events, list) and open_house_events:
        labels = [
            str(ev.get("FormattedDateTime") or "").strip()
            for ev in open_house_events
            if isinstance(ev, dict) and ev.get("FormattedDateTime")
        ]
        open_house = "; ".join(labels) or None

    # Property.Type is a broader category (e.g. "Single Family", "Vacant Land") distinct
    # from Building.Type (specific building format, e.g. "Apartment") already used above.
    property_category = str(prop.get("Type") or item.get("PropertyType") or "").strip() or None

    # Land lives at the item root (not under Property); "0"/empty means no land data,
    # which is the common case for condos/apartments — treat as absent, not a real 0 lot.
    land = item.get("Land") if isinstance(item.get("Land"), dict) else {}
    lot_size_raw = str(land.get("SizeTotal") or "").strip()
    lot_size = lot_size_raw if lot_size_raw and lot_size_raw != "0" else None

    # TimeOnRealtor/Tags carry a human-normalized relative-freshness string (not a real
    # timestamp); parse an approximate hour count for sorting alongside the display text.
    age_display = str(item.get("TimeOnRealtor") or "").strip() or None
    if not age_display:
        tags = item.get("Tags")
        if isinstance(tags, list) and tags and isinstance(tags[0], dict):
            age_display = str(tags[0].get("Label") or "").strip() or None
    age_hours = _parse_relative_age_hours(age_display)

    # First listing photo (medium resolution as a reasonable thumbnail/detail size).
    photos = prop.get("Photo")
    photo_url = None
    if isinstance(photos, list) and photos and isinstance(photos[0], dict):
        photo_url = str(
            photos[0].get("MedResPath") or photos[0].get("HighResPath") or photos[0].get("LowResPath") or ""
        ).strip() or None
        # Only trust photo URLs on Realtor.ca's own CDN; the actor dataset is third-party
        # scraped data and this value gets rendered as a raw <img src> in the UI.
        if photo_url and (urlparse(photo_url).hostname or "").lower() not in _ALLOWED_PHOTO_HOSTS:
            photo_url = None

    alt_url = item.get("AlternateURL")
    video_url = str(alt_url.get("VideoLink") or "").strip() or None if isinstance(alt_url, dict) else None
    # Video/virtual-tour links can legitimately point at various third-party providers
    # (unlike photo_url/url, there's no single trusted host to allowlist here), so instead
    # require a well-formed https:// URL with a real hostname — this is scraped, third-party
    # data rendered as a clickable markdown link in the UI, and must not allow dangerous
    # schemes (e.g. "javascript:", "data:") or malformed values through.
    if video_url:
        parsed_video = urlparse(video_url)
        if parsed_video.scheme != "https" or not parsed_video.hostname:
            video_url = None

    # Individual is a list of listing agents (sometimes co-listed); take the first as the
    # primary contact. No usable email is present in this payload — only an internal
    # ContactId reference used by realtor.ca's own contact form, not a real address.
    agents = item.get("Individual")
    agent_name = agent_phone = brokerage_name = None
    if isinstance(agents, list) and agents and isinstance(agents[0], dict):
        primary = agents[0]
        agent_name = str(primary.get("Name") or "").strip() or None
        phones = primary.get("Phones")
        if isinstance(phones, list) and phones and isinstance(phones[0], dict):
            area = str(phones[0].get("AreaCode") or "").strip()
            number = str(phones[0].get("PhoneNumber") or "").strip()
            agent_phone = f"{area}-{number}" if area and number else (number or None)
        org = primary.get("Organization")
        if isinstance(org, dict):
            brokerage_name = str(org.get("Name") or "").strip() or None

    # Often empty; only a real signal when the source actually reports a price change.
    price_change_display = str(prop.get("PriceChangeTimeOnRealtor") or "").strip() or None

    return Listing(
        id=mls or str(item.get("Id") or ""),
        title=title,
        url=url,
        address=address,
        price=price,
        price_display=price_display,
        bedrooms=bedrooms,
        has_den=has_den,
        bedrooms_display=bedrooms_display,
        sqft=sqft,
        source="Realtor.ca",
        bathrooms=bathrooms,
        description=description_str,
        latitude=lat,
        longitude=lon,
        house_category=house_category,
        ownership_category=ownership,
        stories=stories,
        parking_spaces=parking_spaces,
        parking_type=parking_type,
        listing_type=listing_type if listing_type in ("for_rent", "for_sale") else None,
        postal_code=postal,
        ammenities=ammenities,
        nearby_ammenities=nearby_ammenities,
        open_house=open_house,
        property_category=property_category,
        lot_size=lot_size,
        listing_age_display=age_display,
        listing_age_hours=age_hours,
        photo_url=photo_url,
        video_url=video_url,
        agent_name=agent_name,
        agent_phone=agent_phone,
        brokerage_name=brokerage_name,
        price_change_display=price_change_display,
    )


class ApifyRealtorCaBackend:
    """Canada Realtor.ca search via Apify actor igolaizola/realtor-canada-scraper-ppe."""

    permissions = SourcePermissions(
        licensed_for_public=False,
        listing_types=("for_rent", "for_sale"),
        max_content_age_days=30,
        ai_text_allowed=True,
        attribution="REALTOR.CA",
    )

    def __init__(
        self,
        token: Optional[str] = None,
        actor_id: Optional[str] = None,
        max_items: Optional[int] = None,
        fetch_details: Optional[bool] = None,
        max_retries: Optional[int] = None,
        retry_base_seconds: Optional[float] = None,
        client: Any = None,
    ) -> None:
        self.token = token if token is not None else (os.environ.get("APIFY_TOKEN") or "").strip()
        self.actor_id = (
            actor_id
            or (os.environ.get("APIFY_ACTOR_ID") or "").strip()
            or DEFAULT_ACTOR_ID
        )
        raw_max = max_items
        if raw_max is None:
            try:
                raw_max = int(os.environ.get("APIFY_MAX_ITEMS") or DEFAULT_MAX_ITEMS)
            except ValueError:
                raw_max = DEFAULT_MAX_ITEMS
        self.max_items = max(1, int(raw_max))
        self.fetch_details = (
            _env_bool("APIFY_FETCH_DETAILS", DEFAULT_FETCH_DETAILS)
            if fetch_details is None
            else fetch_details
        )
        if max_retries is None:
            self.max_retries = max(0, _env_int("APIFY_MAX_RETRIES", DEFAULT_MAX_RETRIES))
        else:
            self.max_retries = max(0, int(max_retries))
        if retry_base_seconds is None:
            self.retry_base_seconds = max(
                0.0, _env_float("APIFY_RETRY_BASE_SECONDS", DEFAULT_RETRY_BASE_SECONDS)
            )
        else:
            self.retry_base_seconds = max(0.0, float(retry_base_seconds))
        self._client = client

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        if not self.token:
            raise SearchBackendError(
                "APIFY_TOKEN is not set. Add your Apify API token to .env to run property search."
            )
        try:
            from apify_client import ApifyClient
        except ImportError as e:
            raise SearchBackendError(
                "Rental search backend (apify-client) is not available."
            ) from e
        return ApifyClient(self.token)

    def _fetch_dataset_items(
        self,
        client: Any,
        run_input: dict[str, Any],
        wait: timedelta,
    ) -> list[Any]:
        """One actor call + status check + dataset read. Raises _TransientApifyError on retryable failure."""
        location = run_input.get("location")
        operation = run_input.get("operation")
        logger.debug(
            "Apify fetch start actor=%s location=%s operation=%s maxItems=%s fetchDetails=%s%s",
            self.actor_id,
            location,
            operation,
            run_input.get("maxItems"),
            run_input.get("fetchDetails"),
            format_run_id_suffix(),
        )
        try:
            run = _call_actor(client.actor(self.actor_id), run_input, wait)
        except Exception as e:
            raise _TransientApifyError(
                _MSG_UNAVAILABLE,
                detail=f"{type(e).__name__}: {e}",
            ) from e

        # client.actor(...).call() returns an apify_client Run object (attribute access) on
        # apify-client >= 3.0, or a plain dict (camelCase keys) on < 3.0 — see _run_field().
        dataset_id = _run_field(run, "default_dataset_id", "defaultDatasetId") if run else None
        if not run or not dataset_id:
            raise _TransientApifyError(
                _MSG_UNAVAILABLE,
                detail="missing run or defaultDatasetId",
            )

        status = _run_field(run, "status", "status")
        if status != "SUCCEEDED":
            if status in _IN_FLIGHT_STATUSES:
                raise _TransientApifyError(
                    _MSG_TOO_SLOW,
                    detail=f"status={status}",
                )
            raise _TransientApifyError(
                _MSG_UNAVAILABLE,
                detail=f"status={status}",
            )

        try:
            items = list(client.dataset(dataset_id).iterate_items())
        except Exception as e:
            raise _TransientApifyError(
                _MSG_UNAVAILABLE,
                detail=f"dataset read {type(e).__name__}: {e}",
            ) from e

        if not items:
            logger.warning(
                "Apify fetch succeeded with 0 items location=%s operation=%s%s",
                location,
                operation,
                format_run_id_suffix(),
            )
        return items

    def search(self, filters: RentalSearchFilters) -> RentalSearchResponse:
        listing_type = filters.listing_type or "for_rent"
        run_input = filters_to_run_input(
            filters, self.max_items, fetch_details=self.fetch_details
        )
        wait = (
            ACTOR_CALL_WAIT_DURATION_WITH_DETAILS
            if self.fetch_details
            else ACTOR_CALL_WAIT_DURATION
        )
        location = run_input.get("location")
        operation = run_input.get("operation")
        # DEBUG: adapter.search already owns the INFO search boundary / timing.
        logger.debug(
            "Apify search start %s%s",
            _safe_run_input_summary(run_input),
            format_run_id_suffix(),
        )
        client = self._get_client()
        delays = [0.0, *_retry_delays(self.max_retries, self.retry_base_seconds)]
        items: list[Any] = []
        last_error: Optional[_TransientApifyError] = None
        success_attempt = 0

        with log_stage(
            logger,
            "apify.search",
            level=logging.DEBUG,
            location=location,
            operation=operation,
            maxItems=run_input.get("maxItems"),
            fetchDetails=run_input.get("fetchDetails"),
        ):
            for attempt, delay_before in enumerate(delays):
                if delay_before:
                    time.sleep(delay_before)
                try:
                    items = self._fetch_dataset_items(client, run_input, wait)
                    last_error = None
                    success_attempt = attempt + 1
                    break
                except _TransientApifyError as e:
                    last_error = e
                    is_last = attempt >= len(delays) - 1
                    next_delay = delays[attempt + 1] if not is_last else None
                    logger.warning(
                        "Apify attempt %d/%d failed location=%s operation=%s (%s)%s%s",
                        attempt + 1,
                        len(delays),
                        location,
                        operation,
                        e.detail or e.user_message,
                        f"; retrying in {next_delay:.1f}s" if next_delay is not None else "",
                        format_run_id_suffix(),
                    )
                    if is_last:
                        raise SearchBackendError(e.user_message) from e

            if last_error is not None:
                raise SearchBackendError(last_error.user_message) from last_error

            listings = _map_dataset_items(items, listing_type)
            if self.fetch_details:
                _warn_incomplete_fetch_details(listings)
            before = len(listings)
            listings = post_filter_listings(listings, filters)
            if before != len(listings):
                logger.debug(
                    "Post-fetch filter excluded %d of %d listings",
                    before - len(listings),
                    before,
                )
            # Timing owned by log_stage; keep a compact DEBUG success summary.
            logger.debug(
                "Apify search success location=%s raw_items=%d listings=%d attempt=%d/%d%s",
                location,
                len(items),
                len(listings),
                success_attempt,
                len(delays),
                format_run_id_suffix(),
            )
            if not listings and not items:
                logger.warning(
                    "Apify search succeeded with 0 listings location=%s operation=%s%s",
                    location,
                    operation,
                    format_run_id_suffix(),
                )
            elif not listings:
                logger.warning(
                    "Apify search returned 0 listings after filter "
                    "location=%s raw_items=%d%s",
                    location,
                    len(items),
                    format_run_id_suffix(),
                )
            return RentalSearchResponse(listings=listings, total_count=len(listings))
