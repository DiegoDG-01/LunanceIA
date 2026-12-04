"""Cruza un brief con tenencias y precios y arma el resultado del análisis.

Es una función pura: recibe todo ya cargado (lo carga `BriefAnalyzer`) y devuelve el JSON
que se guarda. Así se prueba con datos fijos y da siempre lo mismo con los mismos datos.
"""

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from application.briefs.analysis.indicators import (
    MIN_CLOSES_FOR_SCORE,
    Technicals,
    compute_technicals,
    technical_score,
)
from application.briefs.analysis.matching import MatchResult
from application.briefs.analysis.reader import BriefAsset, MacroFactor, ParsedBrief
from application.briefs.analysis.scoring import (
    METHOD_VERSION,
    NEUTRAL_BAND,
    NEWS_WEIGHT,
    PROBABILITY_MAX,
    PROBABILITY_MIN,
    TECHNICAL_WEIGHT,
    combined_score,
    confidence,
    news_score,
    persistence_factor,
    probability_up,
    raw_news_sum,
    top_news,
)
from application.briefs.analysis.warnings import AnalysisWarning, WarningCode
from domain.entities.securities.instrument import Instrument

# Un cierre con más días hábiles que esto respecto a la fecha del brief está viejo.
STALE_PRICE_BUSINESS_DAYS = 3
UPCOMING_EVENTS_DAYS = 7
MAX_PREVIOUS_BRIEFS = 2
DISCLAIMER = (
    "Estimación estadística automática basada en noticias y precios históricos; no es "
    "asesoría financiera ni recomendación de compra o venta."
)
LEVEL_LABEL = {
    "critica": "Crítica",
    "importante": "Importante",
    "informativa": "Informativa",
}
DIRECTION_LABEL = {
    "alza": "al alza",
    "baja": "a la baja",
    "incierto": "de efecto incierto",
}


@dataclass(frozen=True, slots=True)
class Position:
    """Lo que tiene el usuario de un instrumento, sumando todas sus cuentas."""

    instrument_id: int
    market_value: Decimal | None
    market_value_mxn: Decimal | None
    cost_basis: Decimal


@dataclass(slots=True)
class AnalysisInput:
    brief_id: str
    brief_date: date
    generated_at: str
    parsed: ParsedBrief
    # Briefs analizables anteriores, el más reciente primero.
    previous: list[ParsedBrief]
    positions: dict[int, Position]
    instruments: dict[int, Instrument]
    match: MatchResult
    # Cierres con operación hasta la fecha del brief, del más viejo al más reciente.
    closes: dict[int, list[tuple[date, float]]]
    # Fechas de splits registrados en la ventana de precios.
    splits: dict[int, list[date]] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class AnalysisOutput:
    result: dict[str, Any]
    prices_as_of: date | None


def business_days_between(start: date, end: date) -> int:
    """Días hábiles (lunes a viernes) después de `start` y hasta `end` incluido."""
    if end <= start:
        return 0
    days = 0
    current = start
    while current < end:
        current += timedelta(days=1)
        if current.weekday() < 5:
            days += 1
    return days


def _round(value: float | Decimal | None, digits: int = 4) -> float | None:
    return round(float(value), digits) if value is not None else None


def _pct(value: float | None) -> float | None:
    return round(value * 100, 2) if value is not None else None


def _technical_phrase(t: Technicals | None, score: float | None) -> str:
    if t is None or score is None:
        return "sin historial de precios suficiente"
    parts = []
    if t.sma50 is not None:
        parts.append(f"precio {'sobre' if t.last_close > t.sma50 else 'bajo'} la SMA50")
    elif t.sma20 is not None:
        parts.append(f"precio {'sobre' if t.last_close > t.sma20 else 'bajo'} la SMA20")
    if t.rsi14 is not None and t.rsi14 > 70:
        parts.append(f"RSI {t.rsi14:.0f} (sobrecompra)")
    elif t.rsi14 is not None and t.rsi14 < 30:
        parts.append(f"RSI {t.rsi14:.0f} (sobreventa)")
    return ", ".join(parts) or "técnico neutral"


def _main_reason(
    assets: list[BriefAsset], t: Technicals | None, score: float | None
) -> str:
    news = top_news(assets)
    technical = _technical_phrase(t, score)
    if news is None:
        return f"Sin noticias en el brief · {technical}"
    return (
        f"{LEVEL_LABEL[news.level]} {DIRECTION_LABEL[news.direction]}: {news.title}"
        f" · {technical}"
    )


def _technicals_dict(
    t: Technicals | None, last_date: date | None
) -> dict[str, Any] | None:
    if t is None:
        return None
    return {
        "sessions": t.sessions,
        "last_close": _round(t.last_close, 6),
        "last_close_date": last_date.isoformat() if last_date else None,
        "return_1d_pct": _pct(t.return_1d),
        "return_5d_pct": _pct(t.return_5d),
        "return_20d_pct": _pct(t.return_20d),
        "return_60d_pct": _pct(t.return_60d),
        "sma20": _round(t.sma20, 6),
        "sma50": _round(t.sma50, 6),
        "distance_sma20_pct": _pct(t.distance_sma20),
        "distance_sma50_pct": _pct(t.distance_sma50),
        "rsi14": _round(t.rsi14, 2),
        "volatility_annual_pct": _pct(t.annual_volatility),
        "max_drawdown_60d_pct": _pct(t.max_drawdown),
    }


def _previous_sums(previous: list[ParsedBrief], tickers: set[str]) -> list[float]:
    sums = []
    for brief in previous[:MAX_PREVIOUS_BRIEFS]:
        news = [n for a in brief.assets if a.ticker in tickers for n in a.news]
        sums.append(raw_news_sum(news, tickers, brief.macro_factors))
    return sums


def _analyze_instrument(
    data: AnalysisInput,
    instrument: Instrument,
    assets: list[BriefAsset],
    total_mxn: Decimal,
) -> dict[str, Any]:
    instrument_id = instrument.id
    assert instrument_id is not None
    warnings: list[AnalysisWarning] = []
    tickers = {a.ticker for a in assets}
    news = [n for a in assets for n in a.news]

    raw = raw_news_sum(news, tickers, data.parsed.macro_factors)
    factor = persistence_factor(raw, _previous_sums(data.previous, tickers))
    n = news_score(raw, factor)
    if not assets:
        warnings.append(
            AnalysisWarning(
                WarningCode.NOT_IN_BRIEF,
                f"{instrument.symbol} no aparece en el brief: sin puntaje de noticias",
            )
        )

    series = data.closes.get(instrument_id, [])
    closes = [c for _, c in series]
    last_date = series[-1][0] if series else None
    technicals = compute_technicals(closes)
    t = technical_score(technicals) if technicals else None
    if not series:
        warnings.append(
            AnalysisWarning(
                WarningCode.NO_PRICES, f"{instrument.symbol}: no hay precios guardados"
            )
        )
    elif len(closes) < MIN_CLOSES_FOR_SCORE:
        warnings.append(
            AnalysisWarning(
                WarningCode.SHORT_HISTORY,
                f"{instrument.symbol}: solo {len(closes)} sesiones de precios; se "
                f"necesitan {MIN_CLOSES_FOR_SCORE} para el técnico",
            )
        )
    splits = [
        d for d in data.splits.get(instrument_id, []) if series and d > series[0][0]
    ]
    if splits and t is not None:
        t = None
        warnings.append(
            AnalysisWarning(
                WarningCode.SPLIT_IN_WINDOW,
                f"{instrument.symbol}: hubo un split el {max(splits).isoformat()} y los "
                "precios no están ajustados; no se usa el técnico",
            )
        )
    stale = (
        last_date is not None
        and business_days_between(last_date, data.brief_date)
        > STALE_PRICE_BUSINESS_DAYS
    )
    if stale:
        warnings.append(
            AnalysisWarning(
                WarningCode.PRICE_STALE,
                f"{instrument.symbol}: el último cierre es del {last_date.isoformat()}",
            )
        )

    s = combined_score(n, t)
    p_up = probability_up(s)
    position = data.positions.get(instrument_id)
    value_mxn = position.market_value_mxn if position else None
    if position is not None and value_mxn is None:
        warnings.append(
            AnalysisWarning(
                WarningCode.NO_MXN_VALUE,
                f"{instrument.symbol}: sin valor en pesos (falta precio o tipo de "
                "cambio); queda fuera de la vista de portafolio",
            )
        )
    pnl_pct = None
    if position and position.market_value is not None and position.cost_basis > 0:
        pnl_pct = float(
            (position.market_value - position.cost_basis) * 100 / position.cost_basis
        )
    return {
        "instrument_uuid": instrument.uuid,
        "symbol": instrument.symbol,
        "name": instrument.name,
        "market": instrument.market.value,
        "brief_tickers": sorted(tickers),
        "held": position is not None,
        "weight_pct": (
            0.0
            if position is None
            else _round(value_mxn * 100 / total_mxn, 2)
            if value_mxn is not None and total_mxn > 0
            else None
        ),
        "market_value_mxn": _round(value_mxn, 2),
        "unrealized_pnl_pct": _round(pnl_pct, 2),
        "news_count": len(news),
        "news_raw_sum": _round(raw),
        "persistence_factor": factor,
        "news_score": _round(n),
        "technical_score": _round(t),
        "score": _round(s),
        "probability_up": p_up,
        "probability_down": 100 - p_up,
        "confidence": confidence(news=news, n=n, t=t, prices_stale=stale).value,
        "main_reason": _main_reason(assets, technicals, t),
        "technicals": _technicals_dict(technicals, last_date),
        "warnings": [w.to_dict() for w in warnings],
        # Para la vista de portafolio; se quita antes de guardar.
        "_value_mxn": value_mxn,
        "_score": s,
    }


def _main_macro_factor(
    factors: list[MacroFactor], assets: list[dict[str, Any]], total_mxn: Decimal
) -> dict[str, Any] | None:
    best: tuple[Decimal, MacroFactor] | None = None
    for factor in factors:
        exposed = sum(
            (
                a["_value_mxn"]
                for a in assets
                if a["_value_mxn"] is not None
                and factor.affected_tickers & set(a["brief_tickers"])
            ),
            Decimal(0),
        )
        if exposed > 0 and (best is None or exposed > best[0]):
            best = (exposed, factor)
    if best is None or total_mxn <= 0:
        return None
    exposed, factor = best
    return {
        "factor": factor.factor,
        "description": factor.description,
        "direction": factor.direction,
        "affected_tickers": sorted(factor.affected_tickers),
        "exposure_pct": _round(exposed * 100 / total_mxn, 2),
    }


def _portfolio(
    assets: list[dict[str, Any]], factors: list[MacroFactor], total_mxn: Decimal
) -> dict[str, Any] | None:
    weighted = [a for a in assets if a["held"] and a["_value_mxn"] is not None]
    if not weighted or total_mxn <= 0:
        return None
    score = sum(float(a["_value_mxn"]) * a["_score"] for a in weighted) / float(
        total_mxn
    )
    bearish = sum(
        (a["_value_mxn"] for a in weighted if a["_score"] < -NEUTRAL_BAND), Decimal(0)
    )
    p_up = probability_up(score)
    return {
        "score": _round(score),
        "probability_up": p_up,
        "probability_down": 100 - p_up,
        "total_value_mxn": _round(total_mxn, 2),
        "bearish_exposure_mxn": _round(bearish, 2),
        "bearish_exposure_pct": _round(bearish * 100 / total_mxn, 2),
        "main_macro_factor": _main_macro_factor(factors, weighted, total_mxn),
    }


def analyze(data: AnalysisInput) -> AnalysisOutput:
    warnings = list(data.parsed.warnings)
    if not data.previous:
        warnings.append(
            AnalysisWarning(
                WarningCode.NO_PREVIOUS_BRIEFS,
                "Sin briefs anteriores analizables: no se mide si las señales se repiten",
            )
        )
    if not data.positions:
        warnings.append(
            AnalysisWarning(WarningCode.NO_HOLDINGS, "No hay tenencias abiertas")
        )
    for asset in data.match.unmatched:
        warnings.append(
            AnalysisWarning(
                WarningCode.TICKER_UNMATCHED,
                f"{asset.ticker} no corresponde a ninguna tenencia ni a un valor del "
                "catálogo",
            )
        )
    for asset, candidates in data.match.ambiguous:
        warnings.append(
            AnalysisWarning(
                WarningCode.TICKER_AMBIGUOUS,
                f"{asset.ticker} es ambiguo ({', '.join(candidates)}); agrega 'symbol' "
                "al activo del brief para desempatar",
            )
        )

    total_mxn = sum(
        (p.market_value_mxn for p in data.positions.values() if p.market_value_mxn),
        Decimal(0),
    )
    instrument_ids = list(dict.fromkeys([*data.positions, *data.match.matched]))
    assets = [
        _analyze_instrument(
            data,
            data.instruments[instrument_id],
            data.match.matched.get(instrument_id, []),
            total_mxn,
        )
        for instrument_id in instrument_ids
        if instrument_id in data.instruments
    ]
    assets.sort(key=lambda a: (-abs(a["_score"]), a["symbol"]))
    portfolio = _portfolio(assets, data.parsed.macro_factors, total_mxn)
    for asset in assets:
        del asset["_value_mxn"], asset["_score"]

    until = data.brief_date + timedelta(days=UPCOMING_EVENTS_DAYS)
    events = [
        {
            "date": e.date.isoformat(),
            "event": e.event,
            "level": e.level,
            "affected_tickers": list(e.affected_tickers),
        }
        for e in data.parsed.upcoming_events
        if data.brief_date <= e.date <= until
    ]
    last_dates = [s[-1][0] for s in data.closes.values() if s]
    prices_as_of = max(last_dates) if last_dates else None
    result = {
        "brief": {
            "brief_id": data.brief_id,
            "date": data.brief_date.isoformat(),
            "generated_at": data.generated_at,
        },
        "method": {
            "version": METHOD_VERSION,
            "horizon_sessions": "1-5",
            "news_weight": NEWS_WEIGHT,
            "technical_weight": TECHNICAL_WEIGHT,
            "probability_bounds": [PROBABILITY_MIN, PROBABILITY_MAX],
        },
        "prices_as_of": prices_as_of.isoformat() if prices_as_of else None,
        "portfolio": portfolio,
        "assets": assets,
        "upcoming_events": events,
        "warnings": [w.to_dict() for w in warnings],
        "disclaimer": DISCLAIMER,
    }
    return AnalysisOutput(result=result, prices_as_of=prices_as_of)
