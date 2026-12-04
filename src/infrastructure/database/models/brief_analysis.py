from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    CHAR,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    func,
)
from sqlalchemy.dialects.mysql import JSON
from sqlalchemy.orm import Mapped, mapped_column

from domain.objects.enums import BriefAnalysisStatus
from infrastructure.database.connection import Base


class BriefAnalysisModel(Base):
    __tablename__ = "brief_analyses"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    # Uno por brief; si el brief se borra, su análisis también.
    market_brief_id: Mapped[int] = mapped_column(
        ForeignKey("market_briefs.id", ondelete="CASCADE"), unique=True
    )
    status: Mapped[BriefAnalysisStatus] = mapped_column(Enum(BriefAnalysisStatus))
    method_version: Mapped[str] = mapped_column(String(10))
    payload_hash: Mapped[str] = mapped_column(CHAR(64))
    prices_as_of: Mapped[date | None] = mapped_column(Date, nullable=True)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
