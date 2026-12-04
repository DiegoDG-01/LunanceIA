"""Lo que el modelo debe devolver al generar un brief.

Solo el contenido editorial: noticias, clasificación, factores macro y eventos. Los
identificadores, fechas, conteos y prioridades máximas los calcula Lunance al armar el
brief (`builder.py`), para no depender de que el modelo sume bien ni de que copie ids.
"""

from typing import Literal

from pydantic import BaseModel, Field

Level = Literal["critica", "importante", "informativa"]
Direction = Literal["alza", "baja", "incierto"]
Magnitude = Literal["alto", "medio", "bajo"]
Horizon = Literal["corto", "mediano"]
Relevance = Literal["alta", "media", "baja"]
Bias = Literal["alza", "baja", "neutral", "incierto"]


class DraftSource(BaseModel):
    name: str = Field(description="Medio o emisor, p. ej. Reuters, El Financiero, BMV")
    url: str = Field(description="URL del artículo o comunicado que leíste")


class DraftImpact(BaseModel):
    direction: Direction
    magnitude: Magnitude
    mechanism: str = Field(description="Por qué movería el precio, en una frase")


class DraftNews(BaseModel):
    level: Level
    title: str
    summary: str = Field(description="Qué pasó, en 1 a 3 frases propias en español")
    investor_relevance: Relevance
    impact: DraftImpact
    horizon: Horizon
    confirmed: bool = Field(
        description="false si no está confirmada o las fuentes se contradicen"
    )
    published_date: str | None = Field(
        default=None, description="AAAA-MM-DD o null si no se sabe"
    )
    sources: list[DraftSource] = Field(default_factory=list)


class DraftAsset(BaseModel):
    ticker: str = Field(description="Exactamente el ticker que se te dio")
    bias: Bias
    headline: str = Field(description="Una línea con lo más importante del activo")
    news: list[DraftNews] = Field(
        default_factory=list,
        description="Vacía si no hay noticias relevantes; no rellenes",
    )


class DraftSummaryItem(BaseModel):
    level: Level
    text: str
    tickers: list[str] = Field(default_factory=list)


class DraftMacroFactor(BaseModel):
    factor: str = Field(description="P. ej. USD/MXN, Fed, Banxico, aranceles")
    description: str
    direction: Direction
    affected_tickers: list[str] = Field(default_factory=list)


class DraftEvent(BaseModel):
    date: str = Field(description="AAAA-MM-DD")
    event: str
    level: Level
    affected_tickers: list[str] = Field(default_factory=list)


class BriefDraft(BaseModel):
    executive_summary: list[DraftSummaryItem] = Field(
        description="De 3 a 6 viñetas, de lo más a lo menos importante"
    )
    assets: list[DraftAsset] = Field(description="Uno por cada ticker que se te dio")
    macro_factors: list[DraftMacroFactor] = Field(default_factory=list)
    upcoming_events: list[DraftEvent] = Field(
        default_factory=list, description="Eventos de los próximos 7 días"
    )
