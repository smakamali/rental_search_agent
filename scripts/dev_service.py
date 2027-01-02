"""Run the web service on this computer: the tables, the API and a worker, in one process.

    python scripts/dev_service.py --samples   made-up homes, no keys, nothing goes online
    python scripts/dev_service.py --real      real searches, which cost money, with the keys in .env

Then start the screens: npm run dev, in web/. Sign in there with any address at example.com.
"""

from __future__ import annotations

import argparse
import os
import secrets
import sys
from contextlib import nullcontext
from pathlib import Path

import uvicorn
from sqlalchemy.exc import OperationalError

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from rental_search_agent.api.app import create_app  # noqa: E402
from rental_search_agent.client import _load_env_file  # noqa: E402
from rental_search_agent.db.access import set_invite  # noqa: E402
from rental_search_agent.db.engine import make_engine, make_sessions, migrate  # noqa: E402
from rental_search_agent.logging_config import configure_logging  # noqa: E402
from rental_search_agent.service_settings import ServiceSettings, StartupError  # noqa: E402
from rental_search_agent.worker.main import STOP_SECONDS, Worker  # noqa: E402

DEFAULTS = {
    "APP_ENV": "local",
    "DATABASE_URL": "postgresql+psycopg://homes:homes@localhost:5433/homes",
    "PUBLIC_ORIGIN": "http://localhost:3100",
    "DEV_SIGN_IN": "true",
}
PAID_KEYS = ("APIFY_TOKEN", "OPENROUTER_API_KEY", "OPENAI_API_KEY", "GOOGLE_MAPS_API_KEY")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    homes = parser.add_mutually_exclusive_group(required=True)
    homes.add_argument("--samples", action="store_true", help="made-up homes; free")
    homes.add_argument("--real", action="store_true", help="real homes; searches cost money")
    parser.add_argument("--port", type=int, default=8100)
    parser.add_argument("--fresh", action="store_true", help="start the database over; only one whose name ends in _test")
    parser.add_argument("--delay", type=float, default=0.5, help="seconds a made-up city search takes")
    args = parser.parse_args()

    if args.samples:
        for name in PAID_KEYS:  # so that a mistake in the samples cannot cost anything
            os.environ.pop(name, None)
        configure_logging(project_root=ROOT)
        from tests.fixtures.sample_providers import sample_providers

        providers = sample_providers(delay=args.delay)
    else:
        _load_env_file(ROOT / ".env")
        providers = nullcontext()
        print("Searches cost money.", flush=True)
    for name, value in DEFAULTS.items():
        os.environ.setdefault(name, value)
    os.environ.setdefault("SESSION_SECRET", secrets.token_urlsafe(32))  # holds only sign-ins under way

    try:
        settings = ServiceSettings.from_env(os.environ)
        if args.fresh:
            from tests.fixtures.databases import create_if_missing

            create_if_missing(settings.database_url, fresh=True)
        app = create_app(settings)
        migrate(settings.database_url)
    except StartupError as e:
        print(e, file=sys.stderr)
        return 1
    except OperationalError:
        print(
            "Postgres did not answer. Start it with: docker compose -f deploy/compose.yaml up -d --wait",
            file=sys.stderr,
        )
        return 1
    sessions = make_sessions(make_engine(settings))
    if settings.dev_sign_in:
        with sessions.begin() as db:
            set_invite(db, "domain", "example.com", "active", added_by="dev")
    with providers:
        worker = Worker(settings, sessions)
        worker.start()
        try:
            # No access log: the address Google sends people back to holds a code.
            uvicorn.run(app, host="127.0.0.1", port=args.port, access_log=False, log_config=None)
        finally:
            worker.stop(5 if args.samples else STOP_SECONDS)
    return 0


if __name__ == "__main__":
    sys.exit(main())
