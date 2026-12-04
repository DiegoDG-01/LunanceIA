"""generación de briefs con IA

Revision ID: c6a9e3f1d7b2
Revises: b4d1f6a2c8e3
Create Date: 2026-12-04 14:00:00.000000

`brief_preferences`: si el usuario pidió que se le genere el brief. `brief_generation_runs`:
cada corrida de generación (programada o a mano) con su estado, tokens y error.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c6a9e3f1d7b2"
down_revision: str | None = "b4d1f6a2c8e3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TRIGGER = sa.Enum("SCHEDULED", "MANUAL", name="briefruntrigger")
STATUS = sa.Enum(
    "RUNNING", "DONE", "FAILED", "SKIPPED", "CONFIG_ERROR", name="briefrunstatus"
)


def upgrade() -> None:
    op.create_table(
        "brief_preferences",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("generation_enabled", sa.Boolean(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.create_table(
        "brief_generation_runs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("uuid", sa.CHAR(length=36), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("trigger", TRIGGER, nullable=False),
        sa.Column("status", STATUS, nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("brief_id", sa.String(length=100), nullable=True),
        sa.Column("model", sa.String(length=120), nullable=True),
        sa.Column("assets_requested", sa.Integer(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("requests", sa.Integer(), nullable=False),
        sa.Column("error", sa.String(length=500), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("uuid"),
    )
    op.create_index(
        "idx_brief_run_user_started",
        "brief_generation_runs",
        ["user_id", "started_at"],
        unique=False,
    )
    op.create_index(
        "idx_brief_run_status", "brief_generation_runs", ["status"], unique=False
    )


def downgrade() -> None:
    op.drop_index("idx_brief_run_status", table_name="brief_generation_runs")
    op.drop_index("idx_brief_run_user_started", table_name="brief_generation_runs")
    op.drop_table("brief_generation_runs")
    op.drop_table("brief_preferences")
    STATUS.drop(op.get_bind(), checkfirst=True)
    TRIGGER.drop(op.get_bind(), checkfirst=True)
