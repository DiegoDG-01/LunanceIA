"""briefs de mercado generados por un bot de IA

Revision ID: a7c3e91d5b24
Revises: d52e8f3b1c20
Create Date: 2026-11-28 23:00:00.000000

`market_briefs`: el JSON que sube el bot (n8n) se guarda entero en `payload`; las demás
columnas solo sirven para ordenar y filtrar. `(user_id, brief_id)` es único: subir el
mismo id otra vez reemplaza el brief.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a7c3e91d5b24"
down_revision: str | None = "d52e8f3b1c20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "market_briefs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("brief_id", sa.String(length=100), nullable=False),
        sa.Column("brief_date", sa.Date(), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("schema_version", sa.String(length=20), nullable=False),
        sa.Column("portfolio_max_priority", sa.String(length=30), nullable=True),
        sa.Column("counts", sa.JSON(), nullable=True),
        sa.Column("payload", sa.JSON(), nullable=False),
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
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "brief_id", name="uq_market_brief_user_brief"),
    )
    op.create_index(
        "idx_market_brief_user_date",
        "market_briefs",
        ["user_id", "brief_date", "generated_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("idx_market_brief_user_date", table_name="market_briefs")
    op.drop_table("market_briefs")
