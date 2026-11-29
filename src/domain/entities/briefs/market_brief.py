"""Brief de mercado: resumen de noticias generado por un bot de IA (n8n).

El contenido (`payload`) se guarda tal cual lo envía el bot; las demás columnas
solo sirven para ordenar y filtrar sin abrir el JSON.
"""

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any


@dataclass
class MarketBriefSummary:
    """Un brief sin su contenido: lo que muestra el listado."""

    user_id: int
    brief_id: str
    brief_date: date
    generated_at: datetime
    schema_version: str
    portfolio_max_priority: str | None = None
    counts: dict[str, Any] | None = None
    id: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass
class MarketBrief(MarketBriefSummary):
    payload: dict[str, Any] = field(default_factory=dict)
