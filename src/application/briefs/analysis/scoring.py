"""Puntaje de noticias N, puntaje combinado S, probabilidad y confianza.

Los pesos y las fórmulas son los del método 1.0 (ver `METHOD_VERSION`). Si cambia alguno,
hay que subir la versión: los análisis guardados con la anterior se recalculan.
"""

import math
from collections.abc import Iterable
from enum import StrEnum

from application.briefs.analysis.reader import BriefAsset, MacroFactor, News

METHOD_VERSION = "1.0"

LEVEL_WEIGHT = {"critica": 3.0, "importante": 2.0, "informativa": 1.0}
MAGNITUDE_WEIGHT = {"alto": 1.0, "medio": 0.6, "bajo": 0.3}
DIRECTION_SIGN = {"alza": 1.0, "baja": -1.0, "incierto": 0.0}
HORIZON_FACTOR = {"corto": 1.0, "mediano": 0.6}
UNCONFIRMED_FACTOR = 0.5
MACRO_WEIGHT = 0.5
PERSISTENT_FACTOR = 1.2
REVERSED_FACTOR = 0.7
NEWS_NORMALIZER = 3.0

NEWS_WEIGHT = 0.6
TECHNICAL_WEIGHT = 0.4
PROBABILITY_SLOPE = 25.0
PROBABILITY_MIN = 25
PROBABILITY_MAX = 75
# |S| por debajo de esto se considera neutral (no cuenta como sesgo bajista).
NEUTRAL_BAND = 0.05
# "Casi todas sin confirmar": esta proporción o más.
MOSTLY_UNCONFIRMED = 0.75
MIN_NEWS_FOR_CONFIDENCE = 2


class Confidence(StrEnum):
    HIGH = "alta"
    MEDIUM = "media"
    LOW = "baja"


def news_contribution(news: News) -> float:
    return (
        LEVEL_WEIGHT[news.level]
        * MAGNITUDE_WEIGHT[news.magnitude]
        * DIRECTION_SIGN[news.direction]
        * (1.0 if news.confirmed else UNCONFIRMED_FACTOR)
        * HORIZON_FACTOR[news.horizon]
    )


def raw_news_sum(
    news: Iterable[News], tickers: Iterable[str], macro_factors: list[MacroFactor]
) -> float:
    """Suma de las noticias más los factores macro que tocan a alguno de `tickers` (cada
    factor cuenta una vez aunque toque a varios tickers del mismo activo)."""
    total = sum(news_contribution(n) for n in news)
    names = set(tickers)
    for factor in macro_factors:
        if factor.affected_tickers & names:
            total += MACRO_WEIGHT * DIRECTION_SIGN[factor.direction]
    return total


def persistence_factor(current: float, previous: list[float]) -> float:
    """×1.2 si el brief anterior con señal para el activo apuntaba igual; ×0.7 si apuntaba
    al revés; ×1 si no hay señal anterior. `previous`: sumas de los briefs anteriores, el
    más reciente primero."""
    if current == 0:
        return 1.0
    for value in previous:
        if value == 0:
            continue
        return PERSISTENT_FACTOR if (value > 0) == (current > 0) else REVERSED_FACTOR
    return 1.0


def news_score(raw_sum: float, factor: float) -> float:
    """N = tanh(suma·persistencia / 3), en [-1, 1]."""
    return math.tanh(raw_sum * factor / NEWS_NORMALIZER)


def combined_score(n: float, t: float | None) -> float:
    """S = 0.6·N + 0.4·T. Sin técnico, T cuenta como neutral (0): con menos evidencia el
    resultado queda más cerca de 50/50."""
    return NEWS_WEIGHT * n + TECHNICAL_WEIGHT * (t if t is not None else 0.0)


def probability_up(score: float) -> int:
    value = round(50 + PROBABILITY_SLOPE * score)
    return max(PROBABILITY_MIN, min(PROBABILITY_MAX, value))


def confidence(
    *,
    news: list[News],
    n: float,
    t: float | None,
    prices_stale: bool,
) -> Confidence:
    """Baja si hay menos de 2 noticias, casi todas sin confirmar, precios viejos, sin
    técnico, o N y T apuntan en sentidos opuestos. Alta si N y T coinciden, hay al menos
    una noticia confirmada crítica o importante y los precios están al día. Si no, media.
    (Un brief viejo baja un nivel más al consultarlo.)"""
    unconfirmed = sum(1 for item in news if not item.confirmed)
    if (
        len(news) < MIN_NEWS_FOR_CONFIDENCE
        or unconfirmed / len(news) >= MOSTLY_UNCONFIRMED
        or prices_stale
        or t is None
        or n * t < 0
    ):
        return Confidence.LOW
    strong_confirmed = any(
        item.confirmed and item.level in ("critica", "importante") for item in news
    )
    if n * t > 0 and strong_confirmed:
        return Confidence.HIGH
    return Confidence.MEDIUM


def downgrade(level: Confidence) -> Confidence:
    return Confidence.LOW if level is not Confidence.HIGH else Confidence.MEDIUM


def top_news(assets: list[BriefAsset]) -> News | None:
    """La noticia que más mueve el puntaje (por valor absoluto)."""
    candidates = [n for a in assets for n in a.news]
    if not candidates:
        return None
    return max(candidates, key=lambda n: abs(news_contribution(n)))
