"""The assistant, summaries, saved searches and account defaults."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"


def _one_of(table: str, column: str, *values: str) -> None:
    op.create_check_constraint(
        op.f(f"ck_{table}_{column}"), table, f"{column} in ({', '.join(repr(v) for v in values)})"
    )


def upgrade() -> None:
    op.add_column("searches", sa.Column("title", sa.String()))
    op.add_column("searches", sa.Column("saved", sa.Boolean(), server_default=sa.text("false"), nullable=False))
    op.add_column("searches", sa.Column("fetched_at", sa.DateTime(timezone=True)))
    op.add_column(
        "searches", sa.Column("chat_notes", postgresql.JSONB(), server_default=sa.text("'[]'"), nullable=False)
    )
    op.add_column("runs", sa.Column("request", postgresql.JSONB(none_as_null=True)))
    op.drop_constraint(op.f("ck_runs_kind"), "runs")
    _one_of("runs", "kind", "search", "rerank", "chat", "summary")
    op.drop_index("uq_runs_one_active_per_search", "runs")
    op.create_index(
        "uq_runs_one_active_per_search",
        "runs",
        ["search_id"],
        unique=True,
        postgresql_where=sa.text("status in ('queued', 'running') and kind <> 'summary'"),
    )
    op.drop_constraint(op.f("ck_usage_events_kind"), "usage_events")
    _one_of("usage_events", "kind", "city_search", "ranking", "chat_message", "summary", "route")
    created = ("created_at", sa.DateTime(timezone=True))
    op.create_table(
        "preferences",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("defaults", postgresql.JSONB(none_as_null=True)),
        sa.Column("budgets", postgresql.JSONB(none_as_null=True), server_default=sa.text("'{}'"), nullable=False),
        sa.Column("view", sa.String()),
        sa.Column("pin_label", sa.String()),
        sa.Column(*created, server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_preferences_user_id"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_preferences")),
    )
    _one_of("preferences", "view", "map", "scorecard")
    _one_of("preferences", "pin_label", "rank", "price", "match")
    op.create_table(
        "summaries",
        sa.Column("search_id", sa.Uuid(), nullable=False),
        sa.Column("listing_id", sa.String(), nullable=False),
        sa.Column("fingerprint", sa.String(), nullable=False),
        sa.Column("result", postgresql.JSONB(none_as_null=True), nullable=False),
        sa.Column(*created, server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["search_id"], ["searches.id"], name=op.f("fk_summaries_search_id"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("search_id", "listing_id", name=op.f("pk_summaries")),
    )
