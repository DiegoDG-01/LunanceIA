"""Empate de tickers y armado del análisis completo con datos fijos."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from application.briefs.analysis.engine import (
    AnalysisInput,
    Position,
    analyze,
    business_days_between,
)
from application.briefs.analysis.matching import match_assets, pick_catalog_match
from application.briefs.analysis.reader import BriefAsset, parse_brief
from domain.entities.securities.instrument import Instrument
from domain.objects.enums import InstrumentType, Market

pytestmark = pytest.mark.unit

BRIEF_DATE = date(2026, 12, 3)  # jueves


def instrument(
    id_: int, symbol: str, market: Market = Market.BMV, tracked: bool = True
) -> Instrument:
    return Instrument(
        id=id_,
        uuid=f"uuid-{id_}",
        market=market,
        symbol=symbol,
        name=f"Emisora {symbol}",
        instrument_type=InstrumentType.STOCK,
        currency="MXN",
        tracked_since=date(2026, 1, 1) if tracked else None,
    )


def asset(ticker: str, symbol: str | None = None, uuid: str | None = None) -> BriefAsset:
    return BriefAsset(ticker=ticker, symbol=symbol, instrument_uuid=uuid)


def series(values: list[float], end: date = BRIEF_DATE) -> list[tuple[date, float]]:
    """Cierres en días hábiles que terminan en `end`."""
    days: list[date] = []
    current = end
    while len(days) < len(values):
        if current.weekday() < 5:
            days.append(current)
        current -= timedelta(days=1)
    return list(zip(reversed(days), values, strict=True))


class TestMatching:
    held = [
        instrument(1, "NAFTRACISHRS"),
        instrument(2, "NUN", Market.SIC),
        instrument(3, "ASURB"),
        instrument(4, "AAPL*", Market.SIC),
        instrument(5, "CEMEXCPO"),
    ]

    @pytest.mark.parametrize(
        ("ticker", "instrument_id"),
        [("NAFTRAC", 1), ("NU", 2), ("ASUR", 3), ("AAPL", 4), ("CEMEX", 5)],
    )
    def test_prefix_maps_the_brief_ticker_to_the_holding(self, ticker, instrument_id):
        result = match_assets([asset(ticker)], self.held)
        assert list(result.matched) == [instrument_id]

    def test_exact_symbol_wins_over_prefix(self):
        pool = [instrument(1, "VT"), instrument(2, "VTI")]
        assert list(match_assets([asset("VT")], pool).matched) == [1]

    def test_ambiguous_prefix_is_not_guessed(self):
        pool = [instrument(1, "GFNORTEO"), instrument(2, "GFNORTEB")]
        result = match_assets([asset("GFNORTE")], pool)
        assert result.matched == {}
        [(ambiguous, candidates)] = result.ambiguous
        assert ambiguous.ticker == "GFNORTE" and len(candidates) == 2

    def test_schema_1_2_symbol_breaks_the_tie(self):
        pool = [instrument(1, "GFNORTEO"), instrument(2, "GFNORTEB")]
        result = match_assets([asset("GFNORTE", symbol="gfnorteo")], pool)
        assert list(result.matched) == [1]

    def test_uuid_comes_first(self):
        result = match_assets([asset("XYZ", uuid="uuid-3")], self.held)
        assert list(result.matched) == [3]

    def test_unmatched(self):
        result = match_assets([asset("NVDA")], self.held)
        assert [a.ticker for a in result.unmatched] == ["NVDA"]

    def test_catalog_accepts_the_sic_star_and_prefers_tracked(self):
        found, _ = pick_catalog_match(
            asset("NVDA"),
            [
                instrument(10, "NVDA*", Market.SIC, tracked=True),
                instrument(11, "NVDA", Market.US, tracked=False),
                instrument(12, "NVDAX", Market.US),
            ],
        )
        assert found is not None and found.id == 10

    def test_catalog_does_not_use_prefixes(self):
        found, exact = pick_catalog_match(asset("NU"), [instrument(1, "NUN")])
        assert found is None and exact == []


def test_business_days_between():
    friday, monday = date(2026, 11, 27), date(2026, 11, 30)
    assert business_days_between(friday, monday) == 1
    assert business_days_between(friday, friday) == 0
    assert business_days_between(monday, friday) == 0


def _brief(**extra) -> dict:
    return {
        "schema_version": "1.1",
        "assets": [
            {
                "ticker": "AAA",
                "news": [
                    {
                        "title": "Resultados récord",
                        "level": "critica",
                        "impact": {"direction": "alza", "magnitude": "alto"},
                        "horizon": "corto",
                        "confirmed": True,
                    },
                    {
                        "title": "Nuevo contrato",
                        "level": "importante",
                        "impact": {"direction": "alza", "magnitude": "medio"},
                        "horizon": "corto",
                        "confirmed": True,
                    },
                ],
            },
            {
                "ticker": "BBB",
                "news": [
                    {
                        "title": "Rebaja de calificación",
                        "level": "importante",
                        "impact": {"direction": "baja", "magnitude": "alto"},
                        "horizon": "corto",
                        "confirmed": True,
                    }
                ],
            },
            {"ticker": "ZZZ", "news": []},
        ],
        "macro_factors": [
            {"factor": "USD/MXN", "direction": "baja", "affected_tickers": ["BBB"]}
        ],
        "upcoming_events": [
            {"date": "2026-12-08", "event": "Banxico", "affected_tickers": ["BBB"]},
            {"date": "2026-12-20", "event": "Muy lejos"},
            {"date": "2026-12-01", "event": "Ya pasó"},
        ],
        **extra,
    }


def _input(payload: dict, *, previous=None, closes=None, splits=None) -> AnalysisInput:
    instruments = {
        1: instrument(1, "AAA"),
        2: instrument(2, "BBB"),
        3: instrument(3, "CCC"),
    }
    positions = {
        1: Position(1, Decimal(6000), Decimal(6000), Decimal(5000)),
        2: Position(2, Decimal(4000), Decimal(4000), Decimal(5000)),
        3: Position(3, None, None, Decimal(1000)),
    }
    parsed = parse_brief(payload)
    up = [100 + i * 0.3 + (1.0 if i % 2 else -1.0) for i in range(80)]
    down = [200 - i * 0.6 + (1.0 if i % 2 else -1.0) for i in range(80)]
    return AnalysisInput(
        brief_id="B-1",
        brief_date=BRIEF_DATE,
        generated_at="2026-12-03T06:30:00-06:00",
        parsed=parsed,
        previous=[parse_brief(p) for p in previous or []],
        positions=positions,
        instruments=instruments,
        match=match_assets(parsed.assets, list(instruments.values())),
        closes=closes if closes is not None else {1: series(up), 2: series(down), 3: []},
        splits=splits or {},
    )


class TestEngine:
    def test_full_result(self):
        result = analyze(_input(_brief())).result
        assets = {a["symbol"]: a for a in result["assets"]}

        aaa, bbb, ccc = assets["AAA"], assets["BBB"], assets["CCC"]
        assert aaa["probability_up"] > 60 and aaa["confidence"] == "alta"
        assert aaa["weight_pct"] == 60.0
        assert aaa["unrealized_pnl_pct"] == 20.0
        assert aaa["main_reason"].startswith("Crítica al alza: Resultados récord")
        assert bbb["probability_up"] < 40 and bbb["probability_down"] > 60
        # El factor macro bajista suma −0.5 a la noticia (−2 × 1).
        assert bbb["news_raw_sum"] == pytest.approx(-2.5)
        # Sin precios ni valor en pesos: S = 0, confianza baja y fuera del portafolio.
        assert ccc["score"] == 0.0 and ccc["confidence"] == "baja"
        codes = {w["code"] for w in ccc["warnings"]}
        assert codes == {"NOT_IN_BRIEF", "NO_PRICES", "NO_MXN_VALUE"}
        # De mayor a menor |S|.
        assert [a["symbol"] for a in result["assets"]][-1] == "CCC"

        portfolio = result["portfolio"]
        assert portfolio["total_value_mxn"] == 10000.0
        assert portfolio["bearish_exposure_mxn"] == 4000.0
        assert portfolio["bearish_exposure_pct"] == 40.0
        assert portfolio["main_macro_factor"]["factor"] == "USD/MXN"
        assert portfolio["main_macro_factor"]["exposure_pct"] == 40.0

        assert [e["event"] for e in result["upcoming_events"]] == ["Banxico"]
        assert {w["code"] for w in result["warnings"]} == {
            "NO_PREVIOUS_BRIEFS",
            "TICKER_UNMATCHED",
        }
        assert result["prices_as_of"] == BRIEF_DATE.isoformat()
        assert "no es asesoría financiera" in result["disclaimer"]

    def test_same_input_same_output(self):
        assert analyze(_input(_brief())).result == analyze(_input(_brief())).result

    def test_persistence_uses_previous_briefs(self):
        flipped = _brief()
        flipped["assets"][0]["news"][0]["impact"]["direction"] = "baja"
        flipped["assets"][0]["news"][1]["impact"]["direction"] = "baja"
        same = analyze(_input(_brief(), previous=[_brief()])).result
        reversed_ = analyze(_input(_brief(), previous=[flipped])).result
        aaa = {a["symbol"]: a for a in same["assets"]}["AAA"]
        aaa_rev = {a["symbol"]: a for a in reversed_["assets"]}["AAA"]
        assert aaa["persistence_factor"] == 1.2
        assert aaa_rev["persistence_factor"] == 0.7
        assert aaa["news_score"] > aaa_rev["news_score"]

    def test_stale_prices_lower_confidence(self):
        up = [100 + i * 0.3 + (1.0 if i % 2 else -1.0) for i in range(80)]
        old = series(up, end=BRIEF_DATE - timedelta(days=8))
        result = analyze(_input(_brief(), closes={1: old, 2: [], 3: []})).result
        aaa = {a["symbol"]: a for a in result["assets"]}["AAA"]
        assert aaa["confidence"] == "baja"
        assert "PRICE_STALE" in {w["code"] for w in aaa["warnings"]}

    def test_split_in_window_drops_the_technical(self):
        result = analyze(
            _input(_brief(), splits={1: [BRIEF_DATE - timedelta(days=10)]})
        ).result
        aaa = {a["symbol"]: a for a in result["assets"]}["AAA"]
        assert aaa["technical_score"] is None
        assert "SPLIT_IN_WINDOW" in {w["code"] for w in aaa["warnings"]}

    def test_brief_asset_not_held_has_zero_weight(self):
        data = _input(_brief())
        data.instruments[9] = instrument(9, "ZZZ")
        data.match.matched[9] = data.match.unmatched
        data.match.unmatched = []
        result = analyze(data).result
        zzz = {a["symbol"]: a for a in result["assets"]}["ZZZ"]
        assert zzz["held"] is False and zzz["weight_pct"] == 0.0
        assert result["portfolio"]["total_value_mxn"] == 10000.0

    def test_no_holdings(self):
        data = _input(_brief())
        data.positions = {}
        data.match = match_assets(data.parsed.assets, [])
        result = analyze(data).result
        assert result["portfolio"] is None
        assert "NO_HOLDINGS" in {w["code"] for w in result["warnings"]}
