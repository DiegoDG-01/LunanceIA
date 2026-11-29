from datetime import date, datetime
from typing import Any

from pydantic import BaseModel


class MarketBriefSummaryResponse(BaseModel):
    """Un brief sin su contenido: sirve para listar y decidir cuál leer."""

    brief_id: str
    brief_date: date
    generated_at: datetime
    schema_version: str
    portfolio_max_priority: str | None
    counts: dict[str, Any] | None
    created_at: datetime | None
    updated_at: datetime | None


class MarketBriefResponse(MarketBriefSummaryResponse):
    # El JSON que subió el bot, sin cambios.
    payload: dict[str, Any]


class UpsertMarketBriefResponse(MarketBriefSummaryResponse):
    # True si el brief es nuevo; False si reemplazó a uno con el mismo id.
    created: bool
