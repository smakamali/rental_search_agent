"""Search from saved preferences: fetch new homes, or re-rank the ones already fetched."""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterator, Mapping
from contextlib import AbstractContextManager, contextmanager, nullcontext
from dataclasses import dataclass, replace
from typing import Any, Literal

from rental_search_agent.adapter import SearchBackendError, search
from rental_search_agent.capability_policy import CapabilityPolicy
from rental_search_agent.client import _get_active_search_criteria_from_messages
from rental_search_agent.filtering import filter_listings
from rental_search_agent.logging_config import clear_run_id, get_run_id, log_stage, new_run_id, set_run_id
from rental_search_agent.models import RentalSearchFilters
from rental_search_agent.preference_apply import (
    SidebarSearchRequest,
    apply_search_preferences,
    make_apply_tool_messages,
    make_rental_search_tool_messages,
    prepare_sidebar_search,
    structural_prefs_for_rerank,
    with_display_rank,
)
from rental_search_agent.preference_resolution import stored_prefs_to_effective
from rental_search_agent.search_progress import (
    PHASE_END,
    PHASE_SKIP,
    PHASE_START,
    STAGE_PREPARE,
    STAGE_SEARCH,
    ProgressCallback,
    invoke_progress,
)
from rental_search_agent.session_runtime import set_has_results, set_searches_used
from rental_search_agent.workflows.state import (
    SearchState,
    add_tool_messages,
    fetch_preferences,
)

logger = logging.getLogger(__name__)

Checkpoint = Callable[[SearchState], None]


@dataclass(frozen=True)
class PreferenceSearchOutcome:
    status: Literal["completed", "rejected", "failed"]  # rejected: never ran. failed: the source failed
    kind: Literal["scrape", "rerank"] | None  # None when the form was incomplete
    state: SearchState


def plan_preference_search(
    state: SearchState,
    new_prefs: Mapping[str, Any],
    previous_prefs: Mapping[str, Any] | None,
    *,
    fresh: bool = False,
) -> SidebarSearchRequest:
    """Decide whether these preferences need a fetch, a re-rank, or more input.

    ``previous_prefs`` is used only when it is not known what the current homes were
    fetched with.
    """
    return prepare_sidebar_search(
        new_prefs,
        previous_prefs if state.fetched_prefs is None else state.fetched_prefs,
        has_master=bool(state.raw_listings()),
        last_filters=state.last_filters(),
        fresh=fresh,
    )


def run_preference_search(
    state: SearchState,
    new_prefs: Mapping[str, Any],
    previous_prefs: Mapping[str, Any] | None,
    *,
    policy: CapabilityPolicy,
    fresh: bool = False,
    only: Mapping[str, Any] | None = None,
    progress: ProgressCallback | None = None,
    checkpoint: Checkpoint | None = None,
    fetching: Callable[[], AbstractContextManager] = nullcontext,
) -> PreferenceSearchOutcome:
    """Fetch when the search itself changed or ``fresh`` asks for it, otherwise re-rank the homes already fetched.

    Bind ``session_runtime`` first and keep the whole run on one thread. ``checkpoint`` is
    called with a state worth saving if the run is cut short: once the search is counted,
    and again once the homes are fetched or the fetch has failed. ``fetching`` is entered
    around the part that costs money, charge and both checkpoints included; raise on entry
    to call it off. ``only`` are filters that preferences cannot say, which a re-rank keeps to. With
    it, even if empty, the preferences are all the limits there are, whatever chat said before.
    """
    save = checkpoint or (lambda _state: None)
    invoke_progress(progress, STAGE_PREPARE, PHASE_START)
    request = plan_preference_search(state, new_prefs, previous_prefs, fresh=fresh)
    if request.kind == "error":
        logger.warning("Sidebar search rejected: %s", request.warnings)
        return _rejected(state, None, request.warnings, progress)
    if request.kind == "rerank":
        with _named_run():
            return _rerank(state, new_prefs, only, progress)
    if not policy.can_scrape():
        return _rejected(state, "scrape", [policy.scrape_denied_message()], progress)
    with _named_run():
        with fetching():
            fetched = _fetch(state, new_prefs, request.filters or {}, policy, progress, save)
        if isinstance(fetched, PreferenceSearchOutcome):
            return fetched
        return _rank(fetched, new_prefs, progress)


@contextmanager
def _named_run() -> Iterator[None]:
    """Name the run in the logs, unless the caller already has."""
    if get_run_id():
        yield
        return
    set_run_id(new_run_id())
    try:
        yield
    finally:
        clear_run_id()


def _rejected(
    state: SearchState,
    kind: Literal["scrape"] | None,
    warnings: list[str],
    progress: ProgressCallback | None,
) -> PreferenceSearchOutcome:
    invoke_progress(progress, STAGE_PREPARE, PHASE_END, False)
    return PreferenceSearchOutcome("rejected", kind, replace(state, warnings=list(warnings)))


def _fetch(
    state: SearchState,
    new_prefs: Mapping[str, Any],
    raw_filters: dict[str, Any],
    policy: CapabilityPolicy,
    progress: ProgressCallback | None,
    save: Checkpoint,
) -> SearchState | PreferenceSearchOutcome:
    """The state with the new homes, not ranked yet, or the outcome if there are none."""
    logger.info("Sidebar search start kind=scrape")
    try:
        filters = RentalSearchFilters.model_validate(raw_filters)
    except Exception as e:
        logger.warning("Sidebar search invalid filters: %s", e, exc_info=True)
        return _rejected(state, "scrape", [f"Could not build search filters: {e}"], progress)
    if len(filters.location_list()) > 1 and not policy.can_multi_city():
        return _rejected(state, "scrape", [policy.multi_city_denied_message()], progress)
    invoke_progress(progress, STAGE_PREPARE, PHASE_END)
    invoke_progress(progress, STAGE_SEARCH, PHASE_START)

    # Charge a guest's credit on the attempt (mirrors the rental_search tool), and save it
    # before the fetch so a failed or interrupted search still counts.
    used = policy.record_scrape()
    set_searches_used(used)
    state = replace(state, searches_used=used)
    save(state)
    try:
        with log_stage(logger, "sidebar_scrape"):
            resp = search(filters)
    except SearchBackendError as e:
        logger.warning("Sidebar search backend failure: %s", e)
        return _failed(state, str(e), progress, save)
    except Exception as e:
        logger.warning("Sidebar search failed: %s", e, exc_info=True)
        return _failed(state, f"Search failed: {e}", progress, save)

    set_has_results(True)
    data = resp.model_dump()
    listings = with_display_rank(data.get("listings") or [])
    data["listings"] = listings
    # Save the homes before ranking them. If ranking is interrupted, the next run can
    # re-rank these instead of paying for the fetch again or using an older search's homes.
    state = replace(
        state,
        messages=add_tool_messages(
            state.messages, make_rental_search_tool_messages(raw_filters, data), state.pending_ask
        ),
        search_master=listings,
        display_list=listings,
        master_list=listings,
        display_source="search",
        last_sort_by=None,
        warnings=[],
        fetched_prefs=fetch_preferences(new_prefs),
    )
    save(state)
    logger.info("Sidebar scrape fetched total_count=%s", data.get("total_count"))
    return state


def _rank(
    state: SearchState, new_prefs: Mapping[str, Any], progress: ProgressCallback | None
) -> PreferenceSearchOutcome:
    result = apply_search_preferences(
        state.search_master, stored_prefs_to_effective(new_prefs), progress=progress, search_stage="close"
    )
    if result.warnings or result.skipped:
        logger.warning(
            "Sidebar scrape apply soft failures warnings=%d skipped=%s",
            len(result.warnings),
            result.skipped,
        )
    logger.info("Sidebar search end kind=scrape display=%s", len(result.listings or []))
    return PreferenceSearchOutcome("completed", "scrape", _with_ranked(state, result))


def _failed(
    state: SearchState, warning: str, progress: ProgressCallback | None, save: Checkpoint
) -> PreferenceSearchOutcome:
    state = replace(state, warnings=[warning])
    save(state)
    invoke_progress(progress, STAGE_SEARCH, PHASE_END, False)
    return PreferenceSearchOutcome("failed", "scrape", state)


def _rerank(
    state: SearchState, new_prefs: Mapping[str, Any], only: Mapping[str, Any] | None, progress: ProgressCallback | None
) -> PreferenceSearchOutcome:
    homes = state.raw_listings()
    if only:
        homes = filter_listings(homes, dict(only)).model_dump()["listings"]
    logger.info("Sidebar search start kind=rerank master=%d", len(homes))
    invoke_progress(progress, STAGE_PREPARE, PHASE_END)
    invoke_progress(progress, STAGE_SEARCH, PHASE_SKIP)
    search_criteria = _get_active_search_criteria_from_messages(state.messages) if only is None else {}
    with log_stage(logger, "sidebar_rerank", master=len(homes)):
        result = apply_search_preferences(
            homes,
            stored_prefs_to_effective(new_prefs),
            structural_prefs=structural_prefs_for_rerank(new_prefs, search_criteria),
            progress=progress,
            search_stage="omit",
        )
    if result.warnings or result.skipped:
        logger.warning(
            "Sidebar rerank soft failures warnings=%d skipped=%s",
            len(result.warnings),
            result.skipped,
        )
    logger.info(
        "Sidebar search end kind=rerank display=%s applied=%s",
        len(result.listings or []),
        result.applied,
    )
    return PreferenceSearchOutcome("completed", "rerank", _with_ranked(state, result))


def _with_ranked(state: SearchState, result) -> SearchState:
    """Put ranked homes into the state, recording the ranking in the conversation."""
    messages = state.messages
    if result.applied:
        messages = add_tool_messages(messages, make_apply_tool_messages(result), state.pending_ask)
    return replace(
        state,
        messages=messages,
        display_list=result.listings,
        master_list=result.listings,
        display_source=result.display_source,
        last_sort_by=result.last_sort_by,
        warnings=list(result.warnings or []),
    )
