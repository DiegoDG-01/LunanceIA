"""Lee un brief con la estructura de referencia (schema 1.1 o 1.2) y lo deja listo para
calcular.

Los briefs son de estructura libre: solo los que siguen la de referencia se pueden
analizar. Los valores enumerados se normalizan (minúsculas, sin acentos); una noticia con
un valor que no se reconoce se descarta con un aviso en vez de tumbar todo el análisis.
"""

import unicodedata
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from application.briefs.analysis.warnings import AnalysisWarning, WarningCode

SUPPORTED_SCHEMA_VERSIONS = frozenset({"1.1", "1.2"})

LEVELS = ("critica", "importante", "informativa")
MAGNITUDES = ("alto", "medio", "bajo")
DIRECTIONS = ("alza", "baja", "incierto")
HORIZONS = ("corto", "mediano")


class UnsupportedBriefSchema(Exception):
    """El brief no sigue la estructura de referencia; el mensaje dice por qué."""


@dataclass(frozen=True, slots=True)
class News:
    title: str
    level: str
    magnitude: str
    direction: str
    horizon: str
    confirmed: bool


@dataclass(slots=True)
class BriefAsset:
    # El ticker tal cual lo escribe el brief, en mayúsculas (`NAFTRAC`).
    ticker: str
    # Solo en 1.2: el símbolo de Lunance y el uuid del instrumento.
    symbol: str | None
    instrument_uuid: str | None
    news: list[News] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class MacroFactor:
    factor: str
    description: str | None
    direction: str
    affected_tickers: frozenset[str]


@dataclass(frozen=True, slots=True)
class UpcomingEvent:
    date: date
    event: str
    level: str | None
    affected_tickers: tuple[str, ...]


@dataclass(slots=True)
class ParsedBrief:
    assets: list[BriefAsset]
    macro_factors: list[MacroFactor]
    upcoming_events: list[UpcomingEvent]
    warnings: list[AnalysisWarning]


def normalize(value: Any) -> str | None:
    """`"Crítica "` → `"critica"`. None si no es texto."""
    if not isinstance(value, str):
        return None
    decomposed = unicodedata.normalize("NFKD", value.strip().lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def _ticker(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    return value.strip().upper()


def _text(value: Any) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _choice(value: Any, allowed: tuple[str, ...], default: str) -> str | None:
    """El valor normalizado si es uno de `allowed`; `default` si viene vacío (null); None si
    trae algo que no se reconoce."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return default
    normalized = normalize(value)
    return normalized if normalized in allowed else None


def _parse_news(raw: Any, ticker: str, warnings: list[AnalysisWarning]) -> News | None:
    if not isinstance(raw, dict):
        warnings.append(
            AnalysisWarning(
                WarningCode.NEWS_IGNORED, f"{ticker}: una noticia no es un objeto"
            )
        )
        return None
    title = _text(raw.get("title")) or "(sin título)"
    impact = raw.get("impact") if isinstance(raw.get("impact"), dict) else {}
    # Sin dato se asume lo más conservador: magnitud baja, sentido incierto, horizonte
    # mediano y sin confirmar. Un valor que no se reconoce descarta la noticia.
    level = _choice(raw.get("level"), LEVELS, "informativa")
    magnitude = _choice(impact.get("magnitude"), MAGNITUDES, "bajo")
    direction = _choice(impact.get("direction"), DIRECTIONS, "incierto")
    horizon = _choice(raw.get("horizon"), HORIZONS, "mediano")
    if level is None or magnitude is None or direction is None or horizon is None:
        warnings.append(
            AnalysisWarning(
                WarningCode.NEWS_IGNORED,
                f"{ticker}: se ignoró «{title}» por un valor no reconocido en level, "
                "impact o horizon",
            )
        )
        return None
    return News(
        title=title,
        level=level,
        magnitude=magnitude,
        direction=direction,
        horizon=horizon,
        confirmed=raw.get("confirmed") is True,
    )


def _parse_assets(
    raw_assets: list[Any], warnings: list[AnalysisWarning]
) -> list[BriefAsset]:
    by_ticker: dict[str, BriefAsset] = {}
    for raw in raw_assets:
        if not isinstance(raw, dict) or (ticker := _ticker(raw.get("ticker"))) is None:
            warnings.append(
                AnalysisWarning(
                    WarningCode.ASSET_IGNORED, "Un activo del brief no trae 'ticker'"
                )
            )
            continue
        asset = by_ticker.get(ticker)
        if asset is None:
            asset = BriefAsset(
                ticker=ticker,
                symbol=_text(raw.get("symbol")),
                instrument_uuid=_text(raw.get("instrument_uuid")),
            )
            by_ticker[ticker] = asset
        else:
            warnings.append(
                AnalysisWarning(
                    WarningCode.DUPLICATE_ASSET,
                    f"{ticker} aparece más de una vez; se juntaron sus noticias",
                )
            )
        raw_news = raw.get("news")
        if raw.get("no_relevant_news") is True or not isinstance(raw_news, list):
            continue
        for item in raw_news:
            if (news := _parse_news(item, ticker, warnings)) is not None:
                asset.news.append(news)
    return list(by_ticker.values())


def _parse_macro(raw: Any, warnings: list[AnalysisWarning]) -> list[MacroFactor]:
    factors: list[MacroFactor] = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        name = _text(item.get("factor")) or "(sin nombre)"
        direction = _choice(item.get("direction"), DIRECTIONS, "incierto")
        if direction is None:
            warnings.append(
                AnalysisWarning(
                    WarningCode.MACRO_IGNORED,
                    f"Factor macro «{name}»: 'direction' no reconocido",
                )
            )
            continue
        affected = item.get("affected_tickers")
        factors.append(
            MacroFactor(
                factor=name,
                description=_text(item.get("description")),
                direction=direction,
                affected_tickers=frozenset(
                    t for t in map(_ticker, affected or []) if t is not None
                )
                if isinstance(affected, list)
                else frozenset(),
            )
        )
    return factors


def _parse_events(raw: Any) -> list[UpcomingEvent]:
    events: list[UpcomingEvent] = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict) or (text := _text(item.get("event"))) is None:
            continue
        try:
            day = date.fromisoformat(str(item.get("date")))
        except ValueError:
            continue
        affected = item.get("affected_tickers")
        events.append(
            UpcomingEvent(
                date=day,
                event=text,
                level=_choice(item.get("level"), LEVELS, "informativa"),
                affected_tickers=tuple(
                    t for t in map(_ticker, affected or []) if t is not None
                )
                if isinstance(affected, list)
                else (),
            )
        )
    return sorted(events, key=lambda e: e.date)


def is_supported(payload: dict[str, Any]) -> bool:
    return str(
        payload.get("schema_version")
    ) in SUPPORTED_SCHEMA_VERSIONS and isinstance(payload.get("assets"), list)


def parse_brief(payload: dict[str, Any]) -> ParsedBrief:
    version = str(payload.get("schema_version"))
    if version not in SUPPORTED_SCHEMA_VERSIONS:
        raise UnsupportedBriefSchema(
            f"schema_version '{version}' no se puede analizar; se necesita "
            f"{' o '.join(sorted(SUPPORTED_SCHEMA_VERSIONS))}"
        )
    if not isinstance(payload.get("assets"), list):
        raise UnsupportedBriefSchema("El brief no trae la lista 'assets'")
    warnings: list[AnalysisWarning] = []
    assets = _parse_assets(payload["assets"], warnings)
    return ParsedBrief(
        assets=assets,
        macro_factors=_parse_macro(payload.get("macro_factors"), warnings),
        upcoming_events=_parse_events(payload.get("upcoming_events")),
        warnings=warnings,
    )
