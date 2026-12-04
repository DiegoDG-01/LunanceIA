"""Tests E2E de la generación de briefs: preferencias, generación a mano en segundo plano,
límites, job programado y que el brief generado se analice solo. El modelo es falso."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from application.briefs.commands.generate_scheduled_briefs import (
    GenerateScheduledBriefsHandler,
)
from application.interfaces.brief_writer import BriefWriterConfigError, BriefWriterError
from domain.entities.briefs.brief_generation import BriefGenerationRun
from domain.objects.enums import BriefRunStatus, BriefRunTrigger
from infrastructure.config.settings import settings
from infrastructure.database.models.brief_generation import BriefGenerationRunModel
from infrastructure.database.repositories.sqlalchemy_brief_generation_repository import (
    SQLAlchemyBriefGenerationRunRepository,
    SQLAlchemyBriefPreferenceRepository,
)
from infrastructure.database.repositories.sqlalchemy_unit_of_work import (
    SQLAlchemyUnitOfWork,
)
from infrastructure.scheduler.brief_jobs import build_brief_generator
from main import app
from presentation.dependencies.market_brief_deps import get_brief_generation_runner

from ..idempotency import with_idempotency_key
from ..unit.application.briefs.fakes import FakeBriefWriter
from .test_brief_analysis_api import (  # noqa: F401 - fixtures
    account,
    buy,
    create_key,
    make_instrument,
    no_backfill,
    save_prices,
)

pytestmark = [pytest.mark.e2e, pytest.mark.asyncio]


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setattr(settings, "BRIEF_GENERATION_ENABLED", True)
    monkeypatch.setattr(settings, "BRIEF_MANUAL_DAILY_LIMIT", 3)
    monkeypatch.setattr(settings, "BRIEF_MAX_ASSETS", 15)


@pytest.fixture
def writer(db_session):
    """El runner en segundo plano usa la sesión del test y el redactor falso."""
    fake = FakeBriefWriter()

    async def runner(user_id: int, run_uuid: str) -> None:
        run = await SQLAlchemyBriefGenerationRunRepository(db_session).get_by_uuid(
            user_id, run_uuid
        )
        assert run is not None
        await build_brief_generator(db_session, writer=fake).run(run)

    app.dependency_overrides[get_brief_generation_runner] = lambda: runner
    return fake


@pytest.fixture
async def holdings(http_client, auth_tokens, db_session):
    headers = auth_tokens.get_auth_headers()
    account_uuid = await account(http_client, headers)
    big = await make_instrument(db_session, "NAFTRACISHRS")
    small = await make_instrument(db_session, "CEMEXCPO")
    await save_prices(db_session, big, [100 + i * 0.3 for i in range(60)])
    await save_prices(db_session, small, [50 - i * 0.1 for i in range(60)])
    await buy(http_client, headers, account_uuid, big, "80")
    await buy(http_client, headers, account_uuid, small, "10")
    return headers


async def user_of_run(db_session, run_uuid: str) -> int:
    return await db_session.scalar(
        select(BriefGenerationRunModel.user_id).where(
            BriefGenerationRunModel.uuid == run_uuid
        )
    )


async def generate(http_client, headers):
    return await http_client.post(
        "/briefs/generate/", headers=with_idempotency_key(headers)
    )


class TestPreferences:
    async def test_default_is_off(self, http_client, auth_tokens):
        response = await http_client.get(
            "/briefs/preferences/", headers=auth_tokens.get_auth_headers()
        )
        assert response.status_code == 200
        assert response.json()["generation_enabled"] is False

    async def test_cannot_turn_on_when_the_server_has_it_off(self, http_client, auth_tokens):
        headers = auth_tokens.get_auth_headers()
        on = await http_client.put(
            "/briefs/preferences/", json={"generation_enabled": True}, headers=headers
        )
        off = await http_client.put(
            "/briefs/preferences/", json={"generation_enabled": False}, headers=headers
        )
        assert on.status_code == 409
        assert on.json()["error_code"] == "BRIEF_GENERATION_DISABLED"
        assert off.status_code == 200

    async def test_turn_on(self, http_client, auth_tokens, enabled):
        headers = auth_tokens.get_auth_headers()
        response = await http_client.put(
            "/briefs/preferences/", json={"generation_enabled": True}, headers=headers
        )
        assert response.status_code == 200
        body = (await http_client.get("/briefs/preferences/", headers=headers)).json()
        assert body["generation_enabled"] is True and body["server_enabled"] is True


class TestManualGeneration:
    async def test_disabled(self, http_client, auth_tokens):
        response = await generate(http_client, auth_tokens.get_auth_headers())
        assert response.status_code == 409

    async def test_generates_saves_and_analyzes(
        self, http_client, holdings, enabled, writer
    ):
        response = await generate(http_client, holdings)

        assert response.status_code == 202, response.text
        run_uuid = response.json()["uuid"]
        assert response.json()["status"] == "RUNNING"

        run = (await http_client.get(f"/briefs/runs/{run_uuid}/", headers=holdings)).json()
        assert run["status"] == "DONE", run
        assert run["brief_id"].startswith("LUNANCE-BRIEF-")
        assert run["assets_requested"] == 2
        assert (run["input_tokens"], run["output_tokens"], run["requests"]) == (1000, 200, 4)
        assert run["model"] == "fake:writer"

        # Lo más pesado primero, y al modelo solo le llega símbolo, nombre y mercado.
        [sent] = writer.requests
        assert [a.ticker for a in sent.assets] == ["NAFTRACISHRS", "CEMEXCPO"]

        brief = (await http_client.get("/briefs/latest/", headers=holdings)).json()
        assert brief["brief_id"] == run["brief_id"]
        assert brief["payload"]["schema_version"] == "1.2"

        analysis = (
            await http_client.get("/briefs/latest/analysis/", headers=holdings)
        ).json()
        assert analysis["status"] == "DONE"
        assets = {a["symbol"]: a for a in analysis["result"]["assets"]}
        assert assets["NAFTRACISHRS"]["brief_tickers"] == ["NAFTRACISHRS"]
        assert assets["NAFTRACISHRS"]["news_count"] == 1
        assert "TICKER_UNMATCHED" not in {
            w["code"] for w in analysis["result"]["warnings"]
        }

    async def test_respects_max_assets(
        self, http_client, holdings, enabled, writer, monkeypatch
    ):
        monkeypatch.setattr(settings, "BRIEF_MAX_ASSETS", 1)
        await generate(http_client, holdings)
        [sent] = writer.requests
        assert [a.ticker for a in sent.assets] == ["NAFTRACISHRS"]

    async def test_without_holdings_is_skipped(
        self, http_client, auth_tokens, enabled, writer
    ):
        headers = auth_tokens.get_auth_headers()
        run_uuid = (await generate(http_client, headers)).json()["uuid"]
        run = (await http_client.get(f"/briefs/runs/{run_uuid}/", headers=headers)).json()
        assert run["status"] == "SKIPPED" and writer.requests == []

    async def test_transient_error_is_retried_once(
        self, http_client, holdings, enabled, writer
    ):
        writer._errors = [BriefWriterError("503", retryable=True)]
        run_uuid = (await generate(http_client, holdings)).json()["uuid"]
        run = (await http_client.get(f"/briefs/runs/{run_uuid}/", headers=holdings)).json()
        assert run["status"] == "DONE" and len(writer.requests) == 2

    async def test_config_error_is_not_retried(
        self, http_client, holdings, enabled, writer
    ):
        writer._errors = [BriefWriterConfigError("key inválida")]
        run_uuid = (await generate(http_client, holdings)).json()["uuid"]
        run = (await http_client.get(f"/briefs/runs/{run_uuid}/", headers=holdings)).json()
        assert run["status"] == "CONFIG_ERROR" and "key inválida" in run["error"]
        assert len(writer.requests) == 1

    async def test_one_at_a_time(
        self, http_client, auth_tokens, db_session, enabled, writer
    ):
        headers = auth_tokens.get_auth_headers()
        first = (await generate(http_client, headers)).json()["uuid"]
        user_id = await user_of_run(db_session, first)
        running = await SQLAlchemyBriefGenerationRunRepository(db_session).create(
            BriefGenerationRun(
                id=None,
                uuid=None,
                user_id=user_id,
                trigger=BriefRunTrigger.MANUAL,
                status=BriefRunStatus.RUNNING,
                started_at=datetime.now(UTC),
            )
        )

        response = await generate(http_client, headers)

        assert response.status_code == 409
        assert response.json()["error_code"] == "BRIEF_GENERATION_IN_PROGRESS"
        assert response.json()["details"][0]["input"] == running.uuid

    async def test_daily_limit(
        self, http_client, holdings, enabled, writer, monkeypatch
    ):
        monkeypatch.setattr(settings, "BRIEF_MANUAL_DAILY_LIMIT", 1)
        assert (await generate(http_client, holdings)).status_code == 202
        second = await generate(http_client, holdings)
        assert second.status_code == 429
        assert int(second.headers["Retry-After"]) > 0

    async def test_runs_list_and_scopes(
        self, http_client, auth_tokens, holdings, enabled, writer
    ):
        await generate(http_client, holdings)
        reader = await create_key(http_client, auth_tokens, ["briefs:read"])
        runs = await http_client.get("/briefs/runs/", headers=reader)
        assert runs.status_code == 200 and len(runs.json()) == 1
        assert (await generate(http_client, reader)).status_code == 403
        missing = await http_client.get(
            "/briefs/runs/00000000-0000-0000-0000-000000000000/", headers=reader
        )
        assert missing.status_code == 404

    async def test_reserved_ids(self, http_client, auth_tokens):
        for brief_id in ("runs", "generate", "preferences"):
            response = await http_client.put(
                f"/briefs/{brief_id}/",
                json={
                    "id": brief_id,
                    "date": "2026-12-03",
                    "generated_at": "2026-12-03T06:30:00-06:00",
                    "schema_version": "1.2",
                },
                headers=auth_tokens.get_auth_headers(),
            )
            assert response.status_code in (400, 405, 422), (brief_id, response.text)


class TestScheduled:
    async def _handler(self, db_session, fake: FakeBriefWriter):
        return GenerateScheduledBriefsHandler(
            preference_repository=SQLAlchemyBriefPreferenceRepository(db_session),
            run_repository=SQLAlchemyBriefGenerationRunRepository(db_session),
            generator_factory=lambda: build_brief_generator(db_session, writer=fake),
            uow=SQLAlchemyUnitOfWork(db_session),
            timezone=settings.BRIEF_TIMEZONE,
        )

    async def test_once_per_day_for_users_who_asked(
        self, http_client, holdings, enabled, db_session
    ):
        await http_client.put(
            "/briefs/preferences/", json={"generation_enabled": True}, headers=holdings
        )
        fake = FakeBriefWriter()
        handler = await self._handler(db_session, fake)

        first = await handler.handle()
        second = await handler.handle()

        assert (first.users, first.done) == (1, 1)
        assert (second.done, second.already_done) == (0, 1)
        assert len(fake.requests) == 1
        runs = (await http_client.get("/briefs/runs/", headers=holdings)).json()
        assert [r["trigger"] for r in runs] == ["SCHEDULED"]

    async def test_nobody_asked(self, db_session, enabled):
        fake = FakeBriefWriter()
        stats = await (await self._handler(db_session, fake)).handle()
        assert stats.users == 0 and fake.requests == []


class TestOrphans:
    async def test_running_runs_fail_after_a_restart(
        self, http_client, auth_tokens, db_session, enabled, writer
    ):
        headers = auth_tokens.get_auth_headers()
        done_uuid = (await generate(http_client, headers)).json()["uuid"]
        runs = SQLAlchemyBriefGenerationRunRepository(db_session)
        user_id = await user_of_run(db_session, done_uuid)
        stale = await runs.create(
            BriefGenerationRun(
                id=None,
                uuid=None,
                user_id=user_id,
                trigger=BriefRunTrigger.MANUAL,
                status=BriefRunStatus.RUNNING,
                started_at=datetime.now(UTC) - timedelta(minutes=5),
            )
        )

        assert await runs.fail_running(datetime.now(UTC), "reinicio") == 1

        failed = await runs.get_by_uuid(user_id, str(stale.uuid))
        finished = await runs.get_by_uuid(user_id, done_uuid)
        assert failed is not None and failed.status == BriefRunStatus.FAILED
        assert failed.error == "reinicio"
        # Las que ya terminaron no se tocan.
        assert finished is not None and finished.status == BriefRunStatus.SKIPPED
