"""Arma el brief (schema 1.2) a partir de lo que redactó el modelo.

Lunance pone todo lo que no es editorial: id, fechas, conteos, prioridades máximas, ids de
noticia y el `symbol`/`instrument_uuid` de cada activo (con eso el análisis empata sin
adivinar). Además corrige lo que el modelo pudo haber hecho mal:

- descarta activos que no se pidieron y agrega vacíos los que faltan;
- una noticia sin fuentes queda como no confirmada;
- los tickers de resumen, factores macro y eventos se limitan a los pedidos.
"""

from dataclasses import dataclass, field
from datetime import date
from typing import Any

from application.briefs.generation.draft import BriefDraft, DraftAsset, DraftNews
from application.interfaces.brief_writer import BriefRequest
from domain.entities.securities.instrument import Instrument

SCHEMA_VERSION = "1.2"
LEVEL_ORDER = {"critica": 0, "importante": 1, "informativa": 2}
DISCLAIMER = "Análisis informativo de noticias generado automáticamente; no es asesoría financiera."


@dataclass(slots=True)
class BuildResult:
    payload: dict[str, Any]
    # Avisos para el registro de la corrida (tickers inventados u omitidos).
    notes: list[str] = field(default_factory=list)


def _ticker(value: str) -> str:
    return value.strip().upper()


def _max_level(levels: list[str]) -> str:
    if not levels:
        return "ninguna"
    return min(levels, key=lambda level: LEVEL_ORDER[level])


def _valid_date(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        return None


def _news_payload(news: DraftNews, news_id: str) -> dict[str, Any]:
    sources = [
        {"name": s.name.strip(), "url": s.url.strip()}
        for s in news.sources
        if s.url.strip().startswith(("http://", "https://"))
    ]
    return {
        "id": news_id,
        "level": news.level,
        "title": news.title.strip(),
        "summary": news.summary.strip(),
        "investor_relevance": news.investor_relevance,
        "impact": {
            "direction": news.impact.direction,
            "magnitude": news.impact.magnitude,
            "mechanism": news.impact.mechanism.strip(),
        },
        "horizon": news.horizon,
        # Sin fuentes no hay cómo verificarla.
        "confirmed": news.confirmed and bool(sources),
        "published_date": _valid_date(news.published_date),
        "sources": sources,
    }


def build_brief(
    request: BriefRequest,
    draft: BriefDraft,
    instruments: dict[str, Instrument],
) -> BuildResult:
    """`instruments`: por ticker pedido, el instrumento de Lunance."""
    notes: list[str] = []
    wanted = [a.ticker for a in request.assets]
    known = set(wanted)

    drafted: dict[str, DraftAsset] = {}
    for item in draft.assets:
        ticker = _ticker(item.ticker)
        if ticker not in known:
            notes.append(f"Se descartó {ticker}: no se pidió")
            continue
        if ticker in drafted:
            drafted[ticker].news.extend(item.news)
        else:
            drafted[ticker] = item.model_copy(deep=True)

    assets: list[dict[str, Any]] = []
    all_news: list[dict[str, Any]] = []
    for asset_request in request.assets:
        ticker = asset_request.ticker
        item = drafted.get(ticker)
        if item is None:
            notes.append(f"El modelo no devolvió {ticker}; queda sin noticias")
        raw_news = sorted(item.news if item else [], key=lambda n: LEVEL_ORDER[n.level])
        news = [
            _news_payload(n, f"{request.brief_id}-{ticker}-{i:02d}")
            for i, n in enumerate(raw_news, start=1)
        ]
        all_news.extend(news)
        instrument = instruments[ticker]
        assets.append(
            {
                "ticker": ticker,
                "symbol": instrument.symbol,
                "instrument_uuid": instrument.uuid,
                "name": instrument.name,
                "markets": [asset_request.market],
                "max_priority": _max_level([n["level"] for n in news]),
                "bias": item.bias if item and news else "neutral",
                "headline": (
                    item.headline.strip()
                    if item and news
                    else "Sin noticias relevantes en el periodo"
                ),
                "no_relevant_news": not news,
                "news": news,
            }
        )

    counts = {
        level: sum(1 for n in all_news if n["level"] == level) for level in LEVEL_ORDER
    }
    counts["total"] = len(all_news)

    def only_known(tickers: list[str]) -> list[str]:
        return [t for t in dict.fromkeys(map(_ticker, tickers)) if t in known]

    summary = sorted(draft.executive_summary, key=lambda s: LEVEL_ORDER[s.level])
    sources: dict[str, dict[str, str]] = {}
    for news in all_news:
        for source in news["sources"]:
            sources.setdefault(
                source["url"], {"title": source["name"], "url": source["url"]}
            )

    now = request.now
    payload: dict[str, Any] = {
        "id": request.brief_id,
        "title": request.brief_id,
        "schema_version": SCHEMA_VERSION,
        "date": now.date().isoformat(),
        "generated_at": now.isoformat(timespec="seconds"),
        "timezone": str(now.tzinfo),
        "period_covered": {
            "from": request.period_from.isoformat(),
            "to": request.period_to.isoformat(),
        },
        "counts": counts,
        "portfolio_max_priority": _max_level([n["level"] for n in all_news]),
        "executive_summary": [
            {
                "order": i,
                "level": item.level,
                "text": item.text.strip(),
                "tickers": only_known(item.tickers),
            }
            for i, item in enumerate(summary, start=1)
        ],
        "assets": assets,
        "macro_factors": [
            {
                "factor": f.factor.strip(),
                "description": f.description.strip(),
                "direction": f.direction,
                "affected_tickers": only_known(f.affected_tickers),
            }
            for f in draft.macro_factors
        ],
        "upcoming_events": [
            {
                "date": day,
                "event": e.event.strip(),
                "level": e.level,
                "affected_tickers": only_known(e.affected_tickers),
            }
            for e in draft.upcoming_events
            if (day := _valid_date(e.date)) is not None
        ],
        "sources": list(sources.values()),
        "generated_by": "lunance",
        "disclaimer": DISCLAIMER,
    }
    return BuildResult(payload=payload, notes=notes)
