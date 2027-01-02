"""Has the model write about one home."""

from __future__ import annotations

from rental_search_agent.db.models import Run, Search
from rental_search_agent.db.summaries import keep_summary, question_about
from rental_search_agent.listing_analysis import describe_listing
from rental_search_agent.logging_config import describe_error
from rental_search_agent.worker.job import Job, Stop, logger


class SummaryJob(Job):
    def load(self, run: Run, search: Search) -> None:
        self.listing_id = (run.request or {})["listing_id"]
        self.question = question_about(search, self.listing_id)
        if self.question is None:  # the homes changed while this waited
            raise Stop("not_started")

    def work(self) -> None:
        asked = self.question
        try:
            written = describe_listing(asked.home, asked.wishes, asked.context)
        except Exception as error:
            logger.warning("No summary: %s", describe_error(error))
            raise Stop("assistant_unavailable") from None
        result = {"text": written["ai_listing_summary"], "matches": written["key_matches"], "gaps": written["key_gaps"]}
        if not result["text"]:
            raise Stop("assistant_unavailable")
        with self.finishing() as (db, search):
            if search.state is not None:  # or the homes expired meanwhile
                keep_summary(db, self.search_id, self.listing_id, asked.fingerprint, result)
