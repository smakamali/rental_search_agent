"""The state of one search, independent of where a UI keeps it."""

from __future__ import annotations

from dataclasses import dataclass, field

from rental_search_agent.client import (
    _get_master_listings_from_messages,
    get_last_rental_search_filters,
)


@dataclass(frozen=True)
class SearchState:
    """One search and its conversation. Workflows return a new state; they never change one."""

    messages: list[dict] = field(default_factory=list)
    display_list: list[dict] = field(default_factory=list)
    master_list: list[dict] = field(default_factory=list)
    search_master: list[dict] = field(default_factory=list)  # homes exactly as fetched
    display_source: str | None = None
    last_sort_by: str | None = None
    warnings: list[str] = field(default_factory=list)
    pending_ask: dict | None = None
    searches_used: int = 0

    def raw_listings(self) -> list[dict]:
        """Homes as fetched, recovered from the conversation when not held directly."""
        return self.search_master or _get_master_listings_from_messages(self.messages)

    def last_filters(self) -> dict | None:
        return get_last_rental_search_filters(self.messages)

    def has_results(self) -> bool:
        return bool(self.display_list or self.search_master)
