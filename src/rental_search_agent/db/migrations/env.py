"""Alembic entry point. The address comes from the caller, or from DATABASE_URL on the command line."""

import os

from alembic import context
from sqlalchemy import create_engine, pool

from rental_search_agent.db.models import Base

url = context.config.attributes.get("database_url") or os.environ["DATABASE_URL"]
engine = create_engine(url, poolclass=pool.NullPool)
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
