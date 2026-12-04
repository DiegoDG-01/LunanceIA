"""análisis de briefs de mercado

Revision ID: b4d1f6a2c8e3
Revises: a7c3e91d5b24
Create Date: 2026-12-04 12:00:00.000000

`brief_analyses`: probabilidad de subida/baja por activo calculada (sin IA) a partir de un
brief, los precios guardados y las tenencias. Uno por brief; se borra con el brief.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b4d1f6a2c8e3"
down_revision: str | None = "a7c3e91d5b24"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

STATUS = sa.Enum(
    "DONE", "UNSUPPORTED_SCHEMA", "FAILED", name="briefanalysisstatus"
)


def upgrade() -> None:
    op.create_table(
        "brief_analyses",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("market_brief_id", sa.Integer(), nullable=False),
        sa.Column("status", STATUS, nullable=False),
        sa.Column("method_version", sa.String(length=10), nullable=False),
        sa.Column("payload_hash", sa.CHAR(length=64), nullable=False),
        sa.Column("prices_as_of", sa.Date(), nullable=True),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.Column("error", sa.String(length=500), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["market_brief_id"], ["market_briefs.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("market_brief_id"),
    )
    op.create_index(
        op.f("ix_brief_analyses_user_id"), "brief_analyses", ["user_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_brief_analyses_user_id"), table_name="brief_analyses")
    op.drop_table("brief_analyses")
    STATUS.drop(op.get_bind(), checkfirst=True)
