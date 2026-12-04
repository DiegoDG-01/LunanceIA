"""Indicadores técnicos sobre cierres diarios (solo días con operación, del más viejo al
más reciente) y el puntaje técnico T.

Todo es aritmética sobre los precios guardados: no hay IA ni datos externos.
"""

import math
from dataclasses import dataclass
from itertools import pairwise
from statistics import fmean, stdev

TRADING_DAYS_PER_YEAR = 252
VOLATILITY_WINDOW = 60
DRAWDOWN_WINDOW = 60
RSI_PERIOD = 14
# Con menos cierres no hay SMA20 ni rendimiento de 20 sesiones: no se calcula T.
MIN_CLOSES_FOR_SCORE = 21


@dataclass(frozen=True, slots=True)
class Technicals:
    sessions: int
    last_close: float
    return_1d: float | None
    return_5d: float | None
    return_20d: float | None
    return_60d: float | None
    sma20: float | None
    sma50: float | None
    distance_sma20: float | None
    distance_sma50: float | None
    rsi14: float | None
    # Desviación estándar de los rendimientos diarios (hasta 60) y su versión anualizada.
    daily_volatility: float | None
    annual_volatility: float | None
    # Caída máxima de pico a valle en las últimas 60 sesiones (negativa o 0).
    max_drawdown: float | None


def period_return(closes: list[float], sessions: int) -> float | None:
    if len(closes) <= sessions or closes[-1 - sessions] <= 0:
        return None
    return closes[-1] / closes[-1 - sessions] - 1


def sma(closes: list[float], window: int) -> float | None:
    if len(closes) < window:
        return None
    return fmean(closes[-window:])


def rsi(closes: list[float], period: int = RSI_PERIOD) -> float | None:
    """RSI de Wilder: promedio de subidas contra promedio de bajadas, suavizado."""
    if len(closes) <= period:
        return None
    changes = [b - a for a, b in pairwise(closes)]
    avg_gain = fmean(max(c, 0.0) for c in changes[:period])
    avg_loss = fmean(max(-c, 0.0) for c in changes[:period])
    for change in changes[period:]:
        avg_gain = (avg_gain * (period - 1) + max(change, 0.0)) / period
        avg_loss = (avg_loss * (period - 1) + max(-change, 0.0)) / period
    if avg_loss == 0:
        return 100.0 if avg_gain > 0 else 50.0
    return 100 - 100 / (1 + avg_gain / avg_loss)


def daily_returns(closes: list[float], window: int) -> list[float]:
    recent = closes[-(window + 1) :]
    return [b / a - 1 for a, b in pairwise(recent) if a > 0]


def daily_volatility(
    closes: list[float], window: int = VOLATILITY_WINDOW
) -> float | None:
    returns = daily_returns(closes, window)
    if len(returns) < MIN_CLOSES_FOR_SCORE - 1:
        return None
    return stdev(returns)


def max_drawdown(closes: list[float], window: int = DRAWDOWN_WINDOW) -> float | None:
    recent = closes[-(window + 1) :]
    if len(recent) < 2:
        return None
    peak = recent[0]
    worst = 0.0
    for close in recent:
        peak = max(peak, close)
        if peak > 0:
            worst = min(worst, close / peak - 1)
    return worst


def compute_technicals(closes: list[float]) -> Technicals | None:
    if not closes:
        return None
    last = closes[-1]
    sma20 = sma(closes, 20)
    sma50 = sma(closes, 50)
    vol = daily_volatility(closes)
    return Technicals(
        sessions=len(closes),
        last_close=last,
        return_1d=period_return(closes, 1),
        return_5d=period_return(closes, 5),
        return_20d=period_return(closes, 20),
        return_60d=period_return(closes, 60),
        sma20=sma20,
        sma50=sma50,
        distance_sma20=last / sma20 - 1 if sma20 else None,
        distance_sma50=last / sma50 - 1 if sma50 else None,
        rsi14=rsi(closes),
        daily_volatility=vol,
        annual_volatility=vol * math.sqrt(TRADING_DAYS_PER_YEAR)
        if vol is not None
        else None,
        max_drawdown=max_drawdown(closes),
    )


def _side(a: float, b: float) -> int:
    """+1 si `a` está arriba de `b`, −1 si está abajo, 0 si son iguales."""
    return (a > b) - (a < b)


def technical_score(t: Technicals) -> float | None:
    """Puntaje técnico T en [-1, 1].

    - tendencia: promedio de +1/−1 (0 si empatan) por precio vs SMA20, precio vs SMA50 y
      SMA20 vs SMA50. Sin SMA50 (menos de 50 cierres) solo cuenta la primera.
    - momentum: tanh del promedio de r5/(σd·√5) y r20/(σd·√20), con σd la volatilidad
      diaria. Mide el movimiento en "movimientos normales" del propio activo.
    - ajuste_rsi: −0.5·(RSI−70)/30 arriba de 70 y +0.5·(30−RSI)/30 abajo de 30 (posible
      reversión); 0 en medio.
    - T = recorte(0.5·tendencia + 0.5·momentum + ajuste_rsi, −1, 1).

    None si no hay SMA20, rendimiento de 20 sesiones o volatilidad.
    """
    if (
        t.sma20 is None
        or t.return_5d is None
        or t.return_20d is None
        or t.daily_volatility is None
    ):
        return None
    sides = [_side(t.last_close, t.sma20)]
    if t.sma50 is not None:
        sides += [_side(t.last_close, t.sma50), _side(t.sma20, t.sma50)]
    trend = sum(sides) / len(sides)

    if t.daily_volatility > 0:
        z5 = t.return_5d / (t.daily_volatility * math.sqrt(5))
        z20 = t.return_20d / (t.daily_volatility * math.sqrt(20))
        momentum = math.tanh((z5 + z20) / 2)
    else:
        momentum = 0.0

    rsi_adjustment = 0.0
    if t.rsi14 is not None:
        if t.rsi14 > 70:
            rsi_adjustment = -0.5 * (t.rsi14 - 70) / 30
        elif t.rsi14 < 30:
            rsi_adjustment = 0.5 * (30 - t.rsi14) / 30

    return max(-1.0, min(1.0, 0.5 * trend + 0.5 * momentum + rsi_adjustment))
