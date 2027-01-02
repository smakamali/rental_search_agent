"""What the browser tests need to see or set in their own database."""

import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from rental_search_agent.db.access import set_invite  # noqa: E402
from rental_search_agent.db.models import UsageEvent, User  # noqa: E402
from tests.fixtures.databases import checked_test_url  # noqa: E402

command, email, *rest = sys.argv[1:]
with Session(create_engine(checked_test_url(os.environ["E2E_DATABASE_URL"]))) as db, db.begin():
    user = select(User.id).where(User.email == email).scalar_subquery()
    if command == "invite":
        set_invite(db, "email", email, "active", added_by="test")
    elif command == "spend":  # as if made earlier today
        now = datetime.now(timezone.utc)
        db.add(UsageEvent(user_id=db.scalar(select(user)), kind=rest[1] if rest[1:] else "city_search", units=int(rest[0]), created_at=now))
    elif command == "spent":
        query = select(func.coalesce(func.sum(UsageEvent.units), 0))
        print(db.scalar(query.where(UsageEvent.user_id == user, UsageEvent.kind == (rest[0] if rest else "city_search"))))
    else:
        sys.exit(f"unknown command {command}")
