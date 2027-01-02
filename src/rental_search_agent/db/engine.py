"""Connections to Postgres."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from rental_search_agent.service_settings import ServiceSettings

MIGRATIONS = Path(__file__).with_name("migrations")


def make_engine(settings: ServiceSettings) -> Engine:
    # Errors name the statement but not its values, which can be someone's address.
    return create_engine(
        settings.database_url, pool_size=10, max_overflow=0, pool_pre_ping=True, hide_parameters=True
    )


def make_sessions(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)


def migrate(database_url: str) -> None:
    """Bring the tables up to date."""
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS).replace("%", "%%"))
    config.attributes["database_url"] = database_url
    command.upgrade(config, "head")
