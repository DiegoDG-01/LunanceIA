"""Generación de briefs con IA: preferencias por usuario y registro de cada corrida."""

from dataclasses import dataclass
from datetime import datetime

from domain.objects.enums import BriefRunStatus, BriefRunTrigger


@dataclass
class BriefPreference:
    user_id: int
    # El usuario pidió que se le genere el brief (además debe estar encendido en el
    # servidor).
    generation_enabled: bool = False
    updated_at: datetime | None = None


@dataclass
class BriefGenerationRun:
    id: int | None
    uuid: str | None
    user_id: int
    trigger: BriefRunTrigger
    status: BriefRunStatus
    started_at: datetime
    finished_at: datetime | None = None
    # Id del brief generado (N8N-... o LUNANCE-BRIEF-...), si se generó.
    brief_id: str | None = None
    model: str | None = None
    assets_requested: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    requests: int = 0
    error: str | None = None
