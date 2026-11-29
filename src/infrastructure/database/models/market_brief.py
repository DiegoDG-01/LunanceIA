from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.mysql import JSON
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.database.connection import Base


class MarketBriefModel(Base):
    __tablename__ = "market_briefs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Id que le pone el bot (p. ej. N8N-BRIEF-STOCK-20261128-2224); es la llave de
    # idempotencia: subir el mismo id otra vez reemplaza el brief.
    brief_id: Mapped[str] = mapped_column(String(100))
    brief_date: Mapped[date] = mapped_column(Date)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    schema_version: Mapped[str] = mapped_column(String(20))
    portfolio_max_priority: Mapped[str | None] = mapped_column(
        String(30), nullable=True
    )
    counts: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        UniqueConstraint("user_id", "brief_id", name="uq_market_brief_user_brief"),
        Index("idx_market_brief_user_date", "user_id", "brief_date", "generated_at"),
    )
