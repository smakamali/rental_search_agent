from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import func, select, update

from rental_search_agent.db.models import Run, Search, UsageEvent
from rental_search_agent.db.searches import save_state
from tests.fixtures.service_data import CRITERIA, searched_state


class Person:
    """Someone at their screen, with one search open."""

    def __init__(self, client, sessions):
        self.client, self.sessions = client, sessions
        self.search_id = client.post("/api/searches").json()["id"]

    def found_homes(self, now=None):
        """Homes for CRITERIA, which are in Vancouver."""
        now = now or datetime.now(timezone.utc)
        with self.sessions.begin() as db:
            search = db.get(Search, self.search_id)
            save_state(search, searched_state(), criteria=CRITERIA, needs=None, warnings=[], now=now, content_days=30)
            search.active_at = now
        return self

    def run(self, action="search", key=None, version=None, search_id=None, fresh=False, **criteria):
        if version is None:
            version = self.client.get(f"/api/searches/{self.search_id}").json()["version"]
        return self.client.post(
            f"/api/searches/{search_id or self.search_id}/runs",
            headers={"Idempotency-Key": key or str(uuid4())},
            json={"action": action, "criteria": {**CRITERIA, **criteria}, "base_version": version, "fresh": fresh},
        )

    def finish_runs(self):
        with self.sessions.begin() as db:
            db.execute(update(Run).values(status="succeeded"))

    def usage(self):
        with self.sessions() as db:
            return [tuple(row) for row in db.execute(select(UsageEvent.kind, UsageEvent.units).order_by(UsageEvent.id))]

    def runs(self):
        with self.sessions() as db:
            return db.scalar(select(func.count()).select_from(Run))
