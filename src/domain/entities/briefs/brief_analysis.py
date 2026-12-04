"""Análisis de un brief: probabilidad de subida/baja por activo, calculada sin IA a partir
de las noticias del brief, los precios guardados y las tenencias del usuario."""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from domain.objects.enums import BriefAnalysisStatus


@dataclass
class BriefAnalysis:
    user_id: int
    market_brief_id: int
    status: BriefAnalysisStatus
    method_version: str
    # SHA-256 del contenido del brief analizado: si el brief se reemplaza, ya no coincide.
    payload_hash: str
    computed_at: datetime
    prices_as_of: date | None = None
    result: dict[str, Any] | None = None
    error: str | None = None
    # Intentos fallidos seguidos; el job deja de reintentar al llegar al tope.
    attempts: int = 0
    id: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
