"""Indicadores técnicos y puntaje T sobre series de precios conocidas."""

import math

import pytest

from application.briefs.analysis.indicators import (
    compute_technicals,
    max_drawdown,
    period_return,
    rsi,
    sma,
    technical_score,
)

pytestmark = pytest.mark.unit


def rising(n: int, start: float = 100.0, step: float = 1.0) -> list[float]:
    return [start + i * step for i in range(n)]


class TestBasics:
    def test_period_return(self):
        assert period_return([100, 110, 121], 2) == pytest.approx(0.21)
        assert period_return([100, 110], 2) is None

    def test_sma_needs_the_full_window(self):
        assert sma([1, 2, 3, 4], 2) == 3.5
        assert sma([1, 2, 3], 4) is None

    def test_rsi_by_hand(self):
        # Cambios +1, -0.5, +1 con periodo 2: ganancia 0.5 → 0.75, pérdida 0.25 → 0.125.
        assert rsi([10, 11, 10.5, 11.5], period=2) == pytest.approx(100 - 100 / 7)

    def test_rsi_extremes(self):
        assert rsi(rising(20)) == 100.0
        assert rsi(rising(20, step=-1)) == 0.0
        assert rsi([5.0] * 20) == 50.0
        assert rsi(rising(14)) is None

    def test_drawdown_from_the_peak(self):
        assert max_drawdown([100, 120, 90, 110]) == pytest.approx(-0.25)
        assert max_drawdown([1, 2, 3]) == 0.0


class TestTechnicals:
    def test_short_history_has_no_long_indicators(self):
        t = compute_technicals(rising(30))
        assert t is not None
        assert t.sma20 is not None and t.sma50 is None
        assert t.return_60d is None and t.distance_sma50 is None

    def test_annual_volatility_scales_daily(self):
        t = compute_technicals([100, 102, 100, 102] * 20)
        assert t is not None and t.daily_volatility is not None
        assert t.annual_volatility == pytest.approx(t.daily_volatility * math.sqrt(252))

    def test_empty(self):
        assert compute_technicals([]) is None


class TestScore:
    def test_steady_rise_is_positive_but_penalized_for_overbought(self):
        # Tendencia +1, momentum ≈ +1, RSI 100 resta 0.5.
        t = compute_technicals(rising(80))
        assert t is not None
        assert technical_score(t) == pytest.approx(0.5, abs=1e-6)

    def test_steady_fall_mirrors_the_rise(self):
        t = compute_technicals(rising(80, start=200, step=-1))
        assert t is not None
        assert technical_score(t) == pytest.approx(-0.5, abs=1e-6)

    def test_flat_price_is_neutral(self):
        t = compute_technicals([50.0] * 80)
        assert t is not None
        assert technical_score(t) == 0.0

    def test_noisy_uptrend_without_extreme_rsi(self):
        closes = [100 + i * 0.2 + (1.5 if i % 2 else -1.5) for i in range(80)]
        t = compute_technicals(closes)
        assert t is not None and t.rsi14 is not None and 30 < t.rsi14 < 70
        score = technical_score(t)
        assert score is not None and 0 < score <= 1

    def test_needs_twenty_one_closes(self):
        assert technical_score(compute_technicals(rising(20))) is None  # type: ignore[arg-type]
        assert technical_score(compute_technicals(rising(21))) is not None  # type: ignore[arg-type]

    def test_is_clamped(self):
        t = compute_technicals(rising(80, step=-1, start=300)[:-1] + [100.0])
        assert t is not None
        score = technical_score(t)
        assert score is not None and -1 <= score <= 1
