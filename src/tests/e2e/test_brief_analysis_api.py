"""Tests E2E del análisis de briefs: tenencias reales, precios guardados y el brief subido
por la API; el análisis se consulta por la API o lo prepara el job."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import cast
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import func, select

from application.briefs.commands.analyze_recent_briefs import (
    AnalyzeRecentBriefsCommand,
    AnalyzeRecentBriefsHandler,
)
from application.interfaces.market_data import ProviderName
from domain.entities.securities.instrument import Instrument
from domain.entities.securities.instrument_price import InstrumentPrice
from domain.objects.enums import InstrumentType, Market
from infrastructure.database.models.brief_analysis import BriefAnalysisModel
from infrastructure.database.repositories.sqlalchemy_instrument_repository import (
    SQLAlchemyInstrumentRepository,
)
from infrastructure.database.repositories.sqlalchemy_market_brief_repository import (
    SQLAlchemyMarketBriefRepository,
)
from infrastructure.database.repositories.sqlalchemy_price_repository import (
    SQLAlchemyInstrumentPriceRepository,
)
from infrastructure.scheduler.brief_jobs import build_brief_analyzer
from main import app
from presentation.dependencies.security_deps import get_instrument_tracker

from ..idempotency import with_idempotency_key

pytestmark = [pytest.mark.e2e, pytest.mark.asyncio]

TODAY = datetime.now(ZoneInfo("America/Mexico_City")).date()


@pytest.fixture(autouse=True)
def no_backfill(http_client):
    """El registro de operaciones dispara un backfill de precios en segundo plano."""

    async def tracker(instrument_id: int, since: date) -> None:
        return None

    app.dependency_overrides[get_instrument_tracker] = lambda: tracker


def business_days(end: date, count: int) -> list[date]:
    days: list[date] = []
    current = end
    while len(days) < count:
        if current.weekday() < 5:
            days.append(current)
        current -= timedelta(days=1)
    return list(reversed(days))


async def make_instrument(db_session, symbol: str) -> Instrument:
    return await SQLAlchemyInstrumentRepository(db_session).save(
        Instrument(
            id=None,
            uuid=None,
            market=Market.BMV,
            symbol=symbol,
            name=f"Emisora {symbol}",
            instrument_type=InstrumentType.STOCK,
            currency="MXN",
            tracked_since=TODAY - timedelta(days=200),
        )
    )


async def save_prices(db_session, instrument: Instrument, values: list[float]) -> None:
    await SQLAlchemyInstrumentPriceRepository(db_session).save_many(
        [
            InstrumentPrice(
                instrument_id=cast(int, instrument.id),
                price_date=day,
                close=Decimal(str(round(value, 2))),
                provider=ProviderName.DATABURSATIL.value,
            )
            for day, value in zip(business_days(TODAY, len(values)), values, strict=True)
        ]
    )


async def buy(http_client, headers, account_uuid: str, instrument: Instrument, qty: str):
    response = await http_client.post(
        "/securities/trades/",
        json={
            "account_uuid": account_uuid,
            "instrument_uuid": instrument.uuid,
            "trade_type": "BUY",
            "trade_date": (TODAY - timedelta(days=150)).isoformat(),
            "quantity": qty,
            "price": "100",
        },
        headers=with_idempotency_key(headers),
    )
    assert response.status_code == 201, response.text


async def account(http_client, headers) -> str:
    response = await http_client.post(
        "/account",
        json={
            "name": "Casa de bolsa",
            "account_type": "INVESTMENT",
            "bank_id": 1,
            "initial_balance": 100000.0,
            "currency": "MXN",
        },
        headers=with_idempotency_key(headers),
    )
    assert response.status_code in (200, 201), response.text
    return response.json()["account_uuid"]


def news(title: str, level: str, direction: str, magnitude: str = "alto") -> dict:
    return {
        "title": title,
        "level": level,
        "impact": {"direction": direction, "magnitude": magnitude},
        "horizon": "corto",
        "confirmed": True,
    }


def make_brief(
    brief_id: str = "TEST-BRIEF-1",
    brief_date: date = TODAY,
    naftrac_direction: str = "alza",
    **extra,
) -> dict:
    return {
        "id": brief_id,
        "schema_version": "1.1",
        "date": brief_date.isoformat(),
        "generated_at": f"{brief_date.isoformat()}T06:30:00-06:00",
        "assets": [
            {
                "ticker": "NAFTRAC",
                "news": [
                    news("Banxico recorta tasa", "critica", naftrac_direction),
                    news("Flujos a México", "importante", naftrac_direction, "medio"),
                ],
            },
            {"ticker": "CEMEX", "news": [news("Aranceles al cemento", "importante", "baja")]},
            {"ticker": "NVDA", "no_relevant_news": True, "news": []},
        ],
        "macro_factors": [
            {"factor": "USD/MXN", "direction": "baja", "affected_tickers": ["CEMEX"]}
        ],
        **extra,
    }


@pytest.fixture
async def portfolio(http_client, auth_tokens, db_session):
    """NAFTRACISHRS en tendencia al alza y CEMEXCPO a la baja, con 80 sesiones."""
    headers = auth_tokens.get_auth_headers()
    account_uuid = await account(http_client, headers)
    naftrac = await make_instrument(db_session, "NAFTRACISHRS")
    cemex = await make_instrument(db_session, "CEMEXCPO")
    await save_prices(
        db_session,
        naftrac,
        [100 + i * 0.3 + (1.0 if i % 2 else -1.0) for i in range(80)],
    )
    await save_prices(
        db_session,
        cemex,
        [200 - i * 0.6 + (1.0 if i % 2 else -1.0) for i in range(80)],
    )
    await buy(http_client, headers, account_uuid, naftrac, "60")
    await buy(http_client, headers, account_uuid, cemex, "40")
    return headers


async def upload(http_client, headers, brief: dict):
    response = await http_client.put(f"/briefs/{brief['id']}/", json=brief, headers=headers)
    assert response.status_code == 200, response.text


async def create_key(http_client, auth_tokens, scopes: list[str]) -> dict[str, str]:
    response = await http_client.post(
        "/api-keys/",
        json={"name": "analysis-key", "scopes": scopes},
        headers=with_idempotency_key(auth_tokens.get_auth_headers()),
    )
    assert response.status_code == 201, response.text
    return {"X-API-Key": response.json()["raw_key"]}


def by_symbol(body: dict) -> dict[str, dict]:
    return {a["symbol"]: a for a in body["result"]["assets"]}


class TestAnalysis:
    async def test_latest_crosses_news_prices_and_holdings(self, http_client, portfolio):
        await upload(http_client, portfolio, make_brief())

        response = await http_client.get("/briefs/latest/analysis/", headers=portfolio)

        assert response.status_code == 200, response.text
        body = response.json()
        assert body["status"] == "DONE" and body["brief_stale"] is False
        assert body["result"]["brief"]["generated_at"].endswith("06:30:00-06:00")
        assets = by_symbol(body)
        naftrac, cemex = assets["NAFTRACISHRS"], assets["CEMEXCPO"]
        assert naftrac["brief_tickers"] == ["NAFTRAC"]
        assert naftrac["probability_up"] > 60
        assert naftrac["confidence"] == "alta"
        assert cemex["probability_down"] > 60
        assert naftrac["technicals"]["sessions"] == 80
        portfolio_view = body["result"]["portfolio"]
        assert portfolio_view["bearish_exposure_pct"] == pytest.approx(
            cemex["weight_pct"]
        )
        codes = {w["code"] for w in body["result"]["warnings"]}
        assert "TICKER_UNMATCHED" in codes  # NVDA no está en el catálogo

    async def test_is_saved_and_reused(self, http_client, portfolio, db_session):
        await upload(http_client, portfolio, make_brief())
        first = await http_client.get("/briefs/TEST-BRIEF-1/analysis/", headers=portfolio)
        second = await http_client.get("/briefs/TEST-BRIEF-1/analysis/", headers=portfolio)

        assert first.json()["computed_at"] == second.json()["computed_at"]
        count = await db_session.scalar(select(func.count()).select_from(BriefAnalysisModel))
        assert count == 1

    async def test_replacing_the_brief_recomputes(self, http_client, portfolio):
        await upload(http_client, portfolio, make_brief())
        before = await http_client.get("/briefs/latest/analysis/", headers=portfolio)
        await upload(http_client, portfolio, make_brief(naftrac_direction="baja"))
        after = await http_client.get("/briefs/latest/analysis/", headers=portfolio)

        assert by_symbol(before.json())["NAFTRACISHRS"]["news_score"] > 0
        assert by_symbol(after.json())["NAFTRACISHRS"]["news_score"] < 0

    async def test_free_form_brief_is_not_analyzed(self, http_client, portfolio):
        await upload(
            http_client,
            portfolio,
            {
                "id": "LIBRE-1",
                "date": TODAY.isoformat(),
                "generated_at": f"{TODAY.isoformat()}T08:00:00-06:00",
                "schema_version": "1.0",
                "resumen": "Semana de alzas",
            },
        )

        response = await http_client.get("/briefs/LIBRE-1/analysis/", headers=portfolio)

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "UNSUPPORTED_SCHEMA"
        assert body["result"] is None and "1.0" in body["error"]

    async def test_old_brief_is_stale_and_less_confident(self, http_client, portfolio):
        old = TODAY - timedelta(days=10)
        await upload(http_client, portfolio, make_brief("OLD-1", brief_date=old))

        response = await http_client.get("/briefs/OLD-1/analysis/", headers=portfolio)

        body = response.json()
        assert body["brief_stale"] is True
        assert all(a["confidence"] != "alta" for a in body["result"]["assets"])
        assert "BRIEF_STALE" in {w["code"] for w in body["result"]["warnings"]}

    async def test_previous_brief_reinforces_the_signal(self, http_client, portfolio):
        yesterday = TODAY - timedelta(days=1)
        await upload(http_client, portfolio, make_brief("PREV-1", brief_date=yesterday))
        await upload(http_client, portfolio, make_brief())

        body = (await http_client.get("/briefs/latest/analysis/", headers=portfolio)).json()

        assert body["result"]["brief"]["brief_id"] == "TEST-BRIEF-1"
        assert by_symbol(body)["NAFTRACISHRS"]["persistence_factor"] == 1.2

    async def test_not_found(self, http_client, auth_tokens):
        headers = auth_tokens.get_auth_headers()
        assert (await http_client.get("/briefs/latest/analysis/", headers=headers)).status_code == 404
        assert (await http_client.get("/briefs/NOPE/analysis/", headers=headers)).status_code == 404


class TestScopes:
    async def test_needs_briefs_and_investments_read(self, http_client, auth_tokens, portfolio):
        await upload(http_client, portfolio, make_brief())
        only_briefs = await create_key(http_client, auth_tokens, ["briefs:read"])
        only_investments = await create_key(http_client, auth_tokens, ["investments:read"])
        both = await create_key(http_client, auth_tokens, ["briefs:read", "investments:read"])

        for headers in (only_briefs, only_investments):
            response = await http_client.get("/briefs/latest/analysis/", headers=headers)
            assert response.status_code == 403
        assert (await http_client.get("/briefs/latest/analysis/", headers=both)).status_code == 200


class TestJob:
    async def test_job_analyzes_recent_briefs_once(self, http_client, portfolio, db_session):
        await upload(http_client, portfolio, make_brief())
        await upload(http_client, portfolio, make_brief("PREV-1", TODAY - timedelta(days=1)))
        handler = AnalyzeRecentBriefsHandler(
            brief_repository=SQLAlchemyMarketBriefRepository(db_session),
            analyzer_factory=lambda: build_brief_analyzer(db_session),
        )
        today = datetime.now(UTC).date()

        first = await handler.handle(AnalyzeRecentBriefsCommand(today=today))
        rows = (await db_session.execute(select(BriefAnalysisModel))).scalars().all()
        computed = {r.market_brief_id: r.computed_at for r in rows}
        second = await handler.handle(AnalyzeRecentBriefsCommand(today=today))
        rows = (await db_session.execute(select(BriefAnalysisModel))).scalars().all()

        assert first.done == 2 and second.done == 2
        # Sin cambios en precios ni tenencias, la segunda vuelta no reescribe nada.
        assert {r.market_brief_id: r.computed_at for r in rows} == computed
