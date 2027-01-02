"""rental-search-admin: who may use the web app, pausing it, and today's use."""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from rental_search_agent.auth_allowlist import parse_allowlist
from rental_search_agent.db.access import parse_entry, set_invite
from rental_search_agent.db.limits import day_start, is_paused, set_paused
from rental_search_agent.db.models import Invite, UsageEvent, User
from rental_search_agent.db.preferences import import_defaults


_KINDS = (
    ("city_search", "City searches"),
    ("ranking", "Ranking updates"),
    ("chat_message", "Messages"),
    ("summary", "Summaries"),
    ("route", "Routes"),
)


def main(argv: list[str] | None = None, sessions: sessionmaker[Session] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="rental-search-admin", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    invites = commands.add_parser("invite", help="who may use the app").add_subparsers(dest="action", required=True)
    for action, text in (("add", "let someone in, or say yes to a request"), ("revoke", "end someone's access")):
        invites.add_parser(action, help=text).add_argument("entry", help="an email address, or a domain such as @example.com")
    invites.add_parser("list").add_argument("--requested", action="store_true", help="only people waiting for an answer")
    invites.add_parser("import-allowlist", help="add everyone in AUTH_ALLOWLIST")
    commands.add_parser("pause", help="stop all paid work now")
    commands.add_parser("resume")
    commands.add_parser("usage", help="what was used today")
    old = commands.add_parser("import-preferences", help="bring over the defaults people saved in Streamlit")
    old.add_argument("path", help="the preferences.db file, which is only read")
    args = parser.parse_args(argv)

    if sessions is None:
        sessions = _sessions_from_env()
    with sessions.begin() as db:
        if args.command == "invite":
            return _invite(db, args)
        if args.command == "import-preferences":
            return _import_preferences(db, args.path)
        if args.command == "usage":
            _usage(db)
        else:
            set_paused(db, args.command == "pause")
            print("Paused. Nothing new that costs money will start." if args.command == "pause" else "Running again.")
    return 0


def _sessions_from_env() -> sessionmaker[Session]:
    from rental_search_agent.client import _load_env_file
    from rental_search_agent.db.engine import make_engine, make_sessions
    from rental_search_agent.service_settings import ServiceSettings

    _load_env_file(Path.cwd() / ".env")
    return make_sessions(make_engine(ServiceSettings.from_env(os.environ)))


def _invite(db: Session, args: argparse.Namespace) -> int:
    if args.action == "list":
        query = select(Invite).order_by(Invite.status, Invite.kind, Invite.value)
        if args.requested:
            query = query.where(Invite.status == "requested")
        for row in db.scalars(query):
            print(f"{row.status:<10} {'@' if row.kind == 'domain' else ''}{row.value}")
        return 0
    if args.action == "import-allowlist":
        emails, domains = parse_allowlist()
        entries = [("email", e) for e in sorted(emails)] + [("domain", d) for d in sorted(domains)]
        for kind, value in entries:  # an invite already here, or taken back, stays as it is
            db.execute(
                insert(Invite)
                .values(kind=kind, value=value, status="active", added_by="allowlist")
                .on_conflict_do_nothing()
            )
        print(f"{len(entries)} in the list.")
        return 0
    try:
        kind, value = parse_entry(args.entry)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    set_invite(db, kind, value, "active" if args.action == "add" else "revoked", added_by="admin")
    print("Invited." if args.action == "add" else "Access ended.")
    return 0


def _import_preferences(db: Session, path: str) -> int:
    try:
        with closing(sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True)) as old:
            saved = "select user_id, email, name, prefs_json from users join preferences using (user_id)"
            people = old.execute(saved).fetchall()
    except sqlite3.Error:
        print(f"{path} is not a file of saved preferences.", file=sys.stderr)
        return 2
    # Without an email there is no account to make.
    done = [import_defaults(db, sub, email, name or "", json.loads(prefs)) for sub, email, name, prefs in people if email]
    print(f"{sum(done)} imported.")
    return 0


def _usage(db: Session) -> None:
    today = UsageEvent.created_at >= day_start(datetime.now(timezone.utc))
    units = func.sum(UsageEvent.units)
    if is_paused(db):
        print("Paid work is paused.")
    for kind, name in _KINDS:
        print(f"{name} today: {db.scalar(select(units).where(today, UsageEvent.kind == kind)) or 0}")
        people = (
            select(User.email, units)
            .join(UsageEvent, UsageEvent.user_id == User.id)
            .where(today, UsageEvent.kind == kind)
            .group_by(User.email)
            .order_by(units.desc())
            .limit(10)
        )
        for email, n in db.execute(people):
            print(f"  {n:>5}  {email}")


if __name__ == "__main__":
    sys.exit(main())
