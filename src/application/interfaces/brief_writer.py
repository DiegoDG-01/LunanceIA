"""Quien redacta un brief: un modelo de IA con búsqueda web.

La aplicación solo conoce esta interfaz; la implementación con pydantic-ai vive en
infraestructura. Al modelo se le manda solo símbolo, nombre y mercado de cada valor:
nunca cantidades ni montos.
"""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol

from application.briefs.generation.draft import BriefDraft


@dataclass(frozen=True, slots=True)
class BriefAssetRequest:
    ticker: str
    name: str
    market: str


@dataclass(frozen=True, slots=True)
class BriefRequest:
    brief_id: str
    # Ahora, en la zona horaria del brief.
    now: datetime
    period_from: date
    period_to: date
    assets: tuple[BriefAssetRequest, ...]


@dataclass(frozen=True, slots=True)
class BriefWriterUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    requests: int = 0


@dataclass(frozen=True, slots=True)
class BriefWriterResult:
    draft: BriefDraft
    usage: BriefWriterUsage
    model_name: str


class BriefWriterError(Exception):
    """No se pudo redactar el brief. `retryable`: vale la pena intentarlo otra vez (límite
    de uso, error 5xx, red)."""

    def __init__(
        self,
        message: str,
        *,
        retryable: bool = False,
        usage: BriefWriterUsage | None = None,
    ):
        super().__init__(message)
        self.retryable = retryable
        self.usage = usage or BriefWriterUsage()


class BriefWriterConfigError(BriefWriterError):
    """La configuración no sirve (key inválida, modelo inexistente o que no sabe usar
    herramientas). Reintentar no ayuda hasta que alguien la corrija."""


class BriefWriter(Protocol):
    @property
    def model_name(self) -> str: ...

    async def write(self, request: BriefRequest) -> BriefWriterResult: ...
