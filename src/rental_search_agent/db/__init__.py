"""Postgres storage for the web service."""

import logging

# Otherwise it names seven plugins whenever a command starts.
logging.getLogger("alembic.runtime.plugins").setLevel(logging.WARNING)
