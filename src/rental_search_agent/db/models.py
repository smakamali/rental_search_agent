"""Tables of the web service. Change them together with a migration in ``migrations/versions``."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    MetaData,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

ACTIVE = ("queued", "running")


def _one_of(column: str, *values: str) -> CheckConstraint:
    return CheckConstraint(f"{column} in ({', '.join(repr(v) for v in values)})", name=column)


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {
        datetime: DateTime(timezone=True),
        dict[str, Any]: JSONB(none_as_null=True),
        list[str]: JSONB(none_as_null=True),
        Any: JSONB(none_as_null=True),
    }


class _Created:
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class User(_Created, Base):
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    google_sub: Mapped[str] = mapped_column(unique=True)
    email: Mapped[str]  # lower case
    name: Mapped[str] = mapped_column(default="", server_default="")
    picture_url: Mapped[str] = mapped_column(default="", server_default="")
    last_seen_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Invite(_Created, Base):
    """Who may use the app. Someone asking to be let in is a row with status ``requested``."""

    __tablename__ = "invites"
    __table_args__ = (
        UniqueConstraint("kind", "value"),
        _one_of("kind", "email", "domain"),
        _one_of("status", "active", "requested", "revoked"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    kind: Mapped[str]
    value: Mapped[str]  # lower case
    status: Mapped[str]
    added_by: Mapped[str] = mapped_column(default="", server_default="")
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class AuthSession(_Created, Base):
    __tablename__ = "auth_sessions"

    token_hash: Mapped[bytes] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime]


class Search(_Created, Base):
    __tablename__ = "searches"
    __table_args__ = (Index(None, "user_id", "updated_at"), _one_of("needs", "ranking", "trips"))

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    criteria: Mapped[dict[str, Any] | None]  # what the homes were searched with
    state: Mapped[dict[str, Any] | None]  # SearchState, through state_codec
    warnings: Mapped[list[str]] = mapped_column(default=list, server_default=text("'[]'"))
    home_count: Mapped[int | None]
    needs: Mapped[str | None]  # why the homes should be ranked again
    title: Mapped[str | None]
    saved: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    fetched_at: Mapped[datetime | None]
    # What the assistant changed, as {"after": how many items of the conversation come first, "text": ...}.
    chat_notes: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, server_default=text("'[]'"))
    version: Mapped[int] = mapped_column(default=0, server_default="0")
    content_expires_at: Mapped[datetime | None]
    expired: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    active_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Run(_Created, Base):
    __tablename__ = "runs"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key"),
        Index(
            "uq_runs_one_active_per_search",
            "search_id",
            unique=True,
            postgresql_where=text("status in ('queued', 'running') and kind <> 'summary'"),
        ),
        Index(None, "status", "created_at"),
        _one_of("kind", "search", "rerank", "chat", "summary"),
        _one_of("status", "queued", "running", "succeeded", "failed", "cancelled"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    search_id: Mapped[UUID] = mapped_column(ForeignKey("searches.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str]
    status: Mapped[str] = mapped_column(default="queued")
    idempotency_key: Mapped[str]
    criteria: Mapped[dict[str, Any]]
    request: Mapped[dict[str, Any] | None]  # what was asked beyond the criteria
    cancel_requested: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    worker: Mapped[str | None]
    lease_until: Mapped[datetime | None]
    fetch_started_at: Mapped[datetime | None]  # from here on it costs money
    error_code: Mapped[str | None]
    finished_at: Mapped[datetime | None]


class RunEvent(_Created, Base):
    __tablename__ = "run_events"

    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), primary_key=True)
    seq: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    type: Mapped[str]
    payload: Mapped[dict[str, Any]] = mapped_column(default=dict)


class UsageEvent(_Created, Base):
    """What was used. Kept without the person when their account is deleted."""

    __tablename__ = "usage_events"
    __table_args__ = (Index(None, "kind", "created_at"), _one_of("kind", "city_search", "ranking", "chat_message", "summary", "route"))

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    run_id: Mapped[UUID | None] = mapped_column(ForeignKey("runs.id", ondelete="SET NULL"), index=True)
    kind: Mapped[str]
    units: Mapped[int]


class AppSetting(_Created, Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(primary_key=True)
    value: Mapped[Any]


class Preferences(_Created, Base):
    """What new searches start with, and how someone likes to look at them."""

    __tablename__ = "preferences"
    __table_args__ = (_one_of("view", "map", "scorecard"), _one_of("pin_label", "rank", "price", "match"))

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    defaults: Mapped[dict[str, Any] | None]  # Criteria, without the budget
    budgets: Mapped[dict[str, Any]] = mapped_column(default=dict, server_default=text("'{}'"))  # by listing type
    view: Mapped[str | None]
    pin_label: Mapped[str | None]


class Summary(_Created, Base):
    """What the model wrote about one home, for as long as ``fingerprint`` still describes the question."""

    __tablename__ = "summaries"

    search_id: Mapped[UUID] = mapped_column(ForeignKey("searches.id", ondelete="CASCADE"), primary_key=True)
    listing_id: Mapped[str] = mapped_column(primary_key=True)
    fingerprint: Mapped[str]
    result: Mapped[dict[str, Any]]
