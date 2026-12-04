from datetime import date, datetime
from typing import Any, Literal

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


# ── Análisis ──────────────────────────────────────────────────


class AnalysisWarningResponse(BaseModel):
    code: str
    message: str


class AnalysisTechnicalsResponse(BaseModel):
    """Indicadores sobre los cierres guardados hasta la fecha del brief. Los porcentajes
    van en puntos (2.5 = 2.5 %)."""

    sessions: int
    last_close: float | None
    last_close_date: date | None
    return_1d_pct: float | None
    return_5d_pct: float | None
    return_20d_pct: float | None
    return_60d_pct: float | None
    sma20: float | None
    sma50: float | None
    distance_sma20_pct: float | None
    distance_sma50_pct: float | None
    rsi14: float | None
    volatility_annual_pct: float | None
    max_drawdown_60d_pct: float | None


class AnalysisAssetResponse(BaseModel):
    instrument_uuid: str | None
    symbol: str
    name: str
    market: str
    # Tickers del brief que se empataron con este valor (vacío: no sale en el brief).
    brief_tickers: list[str]
    # False: está en el brief pero no lo tienes (peso 0).
    held: bool
    weight_pct: float | None
    market_value_mxn: float | None
    unrealized_pnl_pct: float | None
    news_count: int
    news_raw_sum: float | None
    persistence_factor: float
    # N, T y S en [-1, 1]; T es null sin historial de precios suficiente.
    news_score: float | None
    technical_score: float | None
    score: float | None
    probability_up: int
    probability_down: int
    confidence: Literal["alta", "media", "baja"]
    main_reason: str
    technicals: AnalysisTechnicalsResponse | None
    warnings: list[AnalysisWarningResponse]


class AnalysisMacroFactorResponse(BaseModel):
    factor: str
    description: str | None
    direction: str
    affected_tickers: list[str]
    exposure_pct: float | None


class AnalysisPortfolioResponse(BaseModel):
    score: float | None
    probability_up: int
    probability_down: int
    total_value_mxn: float | None
    bearish_exposure_mxn: float | None
    bearish_exposure_pct: float | None
    # El factor macro que toca más peso del portafolio.
    main_macro_factor: AnalysisMacroFactorResponse | None


class AnalysisEventResponse(BaseModel):
    date: date
    event: str
    level: str | None
    affected_tickers: list[str]


class AnalysisMethodResponse(BaseModel):
    version: str
    horizon_sessions: str
    news_weight: float
    technical_weight: float
    probability_bounds: list[int]


class AnalysisBriefRefResponse(BaseModel):
    brief_id: str
    date: date
    generated_at: datetime


class AnalysisResultResponse(BaseModel):
    brief: AnalysisBriefRefResponse
    method: AnalysisMethodResponse
    prices_as_of: date | None
    # null si no hay tenencias con valor en pesos.
    portfolio: AnalysisPortfolioResponse | None
    # Ordenados de mayor a menor |score|.
    assets: list[AnalysisAssetResponse]
    upcoming_events: list[AnalysisEventResponse]
    warnings: list[AnalysisWarningResponse]
    disclaimer: str


class BriefAnalysisResponse(BaseModel):
    brief_id: str
    brief_date: date
    # DONE: hay resultado. UNSUPPORTED_SCHEMA: el brief no sigue la estructura de
    # referencia (1.1/1.2). FAILED: error al calcular; ver `error`.
    status: Literal["DONE", "UNSUPPORTED_SCHEMA", "FAILED"]
    method_version: str
    computed_at: datetime
    # True si el brief ya no es de hoy (ni del día hábil anterior): la confianza bajó un
    # nivel.
    brief_stale: bool
    result: AnalysisResultResponse | None
    error: str | None


# ── Generación ────────────────────────────────────────────────


class BriefPreferenceResponse(BaseModel):
    # Lo que pidió el usuario.
    generation_enabled: bool
    # Si el servidor tiene la generación configurada; si es false, no se genera nada.
    server_enabled: bool
    updated_at: datetime | None


class BriefRunResponse(BaseModel):
    uuid: str
    trigger: Literal["SCHEDULED", "MANUAL"]
    # RUNNING, DONE (brief guardado en `brief_id`), SKIPPED (sin tenencias),
    # FAILED (ver `error`) o CONFIG_ERROR (el modelo o la key no sirven).
    status: Literal["RUNNING", "DONE", "FAILED", "SKIPPED", "CONFIG_ERROR"]
    started_at: datetime
    finished_at: datetime | None
    brief_id: str | None
    model: str | None
    assets_requested: int
    input_tokens: int
    output_tokens: int
    requests: int
    error: str | None
