"""Lectura del brief (schema 1.1/1.2) y fórmulas de N, S, probabilidad y confianza."""

import math

import pytest

from application.briefs.analysis.reader import (
    News,
    UnsupportedBriefSchema,
    is_supported,
    parse_brief,
)
from application.briefs.analysis.scoring import (
    Confidence,
    combined_score,
    confidence,
    downgrade,
    news_contribution,
    news_score,
    persistence_factor,
    probability_up,
    raw_news_sum,
)
from application.briefs.analysis.warnings import WarningCode

pytestmark = pytest.mark.unit


def news(
    level="importante",
    magnitude="medio",
    direction="alza",
    horizon="corto",
    confirmed=True,
) -> News:
    return News("x", level, magnitude, direction, horizon, confirmed)


def brief(assets, **extra) -> dict:
    return {"schema_version": "1.1", "assets": assets, **extra}


class TestReader:
    @pytest.mark.parametrize(
        "payload",
        [
            {"schema_version": "1.0", "assets": []},
            {"schema_version": "2.0", "assets": []},
            {"schema_version": "1.1", "noticias": []},
            {"schema_version": "1.2", "assets": {"VT": {}}},
        ],
    )
    def test_only_the_reference_structure_is_analyzable(self, payload):
        assert not is_supported(payload)
        with pytest.raises(UnsupportedBriefSchema):
            parse_brief(payload)

    def test_values_are_normalized(self):
        parsed = parse_brief(
            brief(
                [
                    {
                        "ticker": " nu ",
                        "news": [
                            {
                                "title": "Licencia bancaria",
                                "level": "Crítica",
                                "impact": {"direction": "ALZA", "magnitude": "Alto"},
                                "horizon": "Corto",
                                "confirmed": True,
                            }
                        ],
                    }
                ]
            )
        )
        [asset] = parsed.assets
        assert asset.ticker == "NU"
        assert asset.news == [
            News("Licencia bancaria", "critica", "alto", "alza", "corto", True)
        ]

    def test_missing_values_take_the_conservative_default(self):
        parsed = parse_brief(brief([{"ticker": "VT", "news": [{"title": "Algo"}]}]))
        assert parsed.assets[0].news == [
            News("Algo", "informativa", "bajo", "incierto", "mediano", False)
        ]

    def test_unknown_value_drops_only_that_news(self):
        parsed = parse_brief(
            brief(
                [
                    {
                        "ticker": "VT",
                        "news": [
                            {"title": "Rara", "level": "urgente"},
                            {"title": "Buena", "level": "importante"},
                        ],
                    }
                ]
            )
        )
        assert [n.title for n in parsed.assets[0].news] == ["Buena"]
        assert [w.code for w in parsed.warnings] == [WarningCode.NEWS_IGNORED]

    def test_duplicate_tickers_are_merged(self):
        parsed = parse_brief(
            brief(
                [
                    {"ticker": "VT", "news": [{"title": "a"}]},
                    {"ticker": "vt", "news": [{"title": "b"}]},
                ]
            )
        )
        [asset] = parsed.assets
        assert [n.title for n in asset.news] == ["a", "b"]
        assert parsed.warnings[0].code == WarningCode.DUPLICATE_ASSET

    def test_no_relevant_news_ignores_the_list(self):
        parsed = parse_brief(
            brief([{"ticker": "VT", "no_relevant_news": True, "news": [{"title": "a"}]}])
        )
        assert parsed.assets[0].news == []

    def test_schema_1_2_keeps_symbol_and_uuid(self):
        parsed = parse_brief(
            {
                "schema_version": "1.2",
                "assets": [
                    {"ticker": "NAFTRAC", "symbol": "NAFTRACISHRS", "instrument_uuid": "u-1"}
                ],
            }
        )
        assert parsed.assets[0].symbol == "NAFTRACISHRS"
        assert parsed.assets[0].instrument_uuid == "u-1"

    def test_macro_and_events(self):
        parsed = parse_brief(
            brief(
                [],
                macro_factors=[
                    {"factor": "USD/MXN", "direction": "baja", "affected_tickers": ["ivvpeso"]},
                    {"factor": "Raro", "direction": "lateral"},
                ],
                upcoming_events=[
                    {"date": "2026-12-10", "event": "Fed", "affected_tickers": ["VT"]},
                    {"date": "no es fecha", "event": "x"},
                ],
            )
        )
        [factor] = parsed.macro_factors
        assert factor.affected_tickers == frozenset({"IVVPESO"})
        assert [e.event for e in parsed.upcoming_events] == ["Fed"]
        assert parsed.warnings[0].code == WarningCode.MACRO_IGNORED


class TestNewsScore:
    def test_contribution_multiplies_every_factor(self):
        assert news_contribution(news("critica", "alto", "alza", "corto", True)) == 3.0
        assert news_contribution(
            news("importante", "medio", "baja", "mediano", False)
        ) == pytest.approx(-2 * 0.6 * 0.5 * 0.6)
        assert news_contribution(news(direction="incierto")) == 0.0

    def test_macro_counts_once_per_factor(self):
        parsed = parse_brief(
            brief(
                [],
                macro_factors=[
                    {
                        "factor": "USD/MXN",
                        "direction": "baja",
                        "affected_tickers": ["ASUR", "ASURB"],
                    }
                ],
            )
        )
        total = raw_news_sum([news()], {"ASUR", "ASURB"}, parsed.macro_factors)
        assert total == pytest.approx(1.2 - 0.5)

    @pytest.mark.parametrize(
        ("current", "previous", "factor"),
        [
            (2.0, [1.0], 1.2),
            (2.0, [-1.0], 0.7),
            (2.0, [0.0, -3.0], 0.7),
            (2.0, [], 1.0),
            (0.0, [5.0], 1.0),
        ],
    )
    def test_persistence(self, current, previous, factor):
        assert persistence_factor(current, previous) == factor

    def test_news_score_is_tanh_of_a_third(self):
        assert news_score(3.0, 1.2) == pytest.approx(math.tanh(1.2))


class TestCombined:
    def test_missing_technical_counts_as_neutral(self):
        # El ejemplo del plan: N = 0.8 sin gráfica → S = 0.48 → 62 %.
        assert combined_score(0.8, None) == pytest.approx(0.48)
        assert probability_up(combined_score(0.8, None)) == 62
        assert probability_up(combined_score(0.8, 0.8)) == 70
        assert probability_up(combined_score(0.8, -0.5)) == 57

    @pytest.mark.parametrize(("score", "p"), [(1, 75), (-1, 25), (5, 75), (0, 50)])
    def test_probability_is_bounded(self, score, p):
        assert probability_up(score) == p


class TestConfidence:
    strong = [news("critica"), news("importante")]

    def test_high_when_news_and_chart_agree(self):
        assert confidence(news=self.strong, n=0.5, t=0.3, prices_stale=False) is Confidence.HIGH

    @pytest.mark.parametrize(
        "kwargs",
        [
            {"news": [news()], "n": 0.5, "t": 0.3, "prices_stale": False},
            {"news": strong, "n": 0.5, "t": -0.3, "prices_stale": False},
            {"news": strong, "n": 0.5, "t": None, "prices_stale": False},
            {"news": strong, "n": 0.5, "t": 0.3, "prices_stale": True},
            {
                "news": [news(confirmed=False)] * 3 + [news()],
                "n": 0.5,
                "t": 0.3,
                "prices_stale": False,
            },
        ],
    )
    def test_low(self, kwargs):
        assert confidence(**kwargs) is Confidence.LOW

    def test_medium_without_strong_confirmed_news(self):
        weak = [news("informativa"), news("informativa")]
        assert confidence(news=weak, n=0.5, t=0.3, prices_stale=False) is Confidence.MEDIUM

    def test_downgrade(self):
        assert downgrade(Confidence.HIGH) is Confidence.MEDIUM
        assert downgrade(Confidence.MEDIUM) is Confidence.LOW
        assert downgrade(Confidence.LOW) is Confidence.LOW
