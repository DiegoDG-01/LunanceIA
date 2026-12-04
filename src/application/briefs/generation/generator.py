"""Genera el brief de un usuario: elige los activos, le pide al modelo que redacte, arma el
brief y lo guarda igual que si lo hubiera subido n8n.

El resultado de cada intento queda en la corrida (`BriefGenerationRun`): estado, tokens y
error. Así se ve qué pasó y cuánto costó sin revisar los logs.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from application.briefs.commands.upsert_market_brief import (
    UpsertMarketBriefCommand,
    UpsertMarketBriefHandler,
)
from application.briefs.generation.builder import build_brief
from application.interfaces.brief_writer import (
    BriefAssetRequest,
    BriefRequest,
    BriefWriter,
    BriefWriterConfigError,
    BriefWriterError,
    BriefWriterUsage,
)
from application.securities.services.valuation import HoldingValuer
from domain.entities.briefs.brief_generation import BriefGenerationRun
from domain.entities.securities.instrument import Instrument
from domain.objects.enums import BriefRunStatus
from domain.repositories.briefs.brief_generation_repository import (
    BriefGenerationRunRepository,
)
from domain.repositories.securities.instrument_repository import InstrumentRepository
from domain.repositories.securities.trade_repository import SecurityHoldingRepository
from domain.repositories.unit_of_work import AbstractUnitOfWork

logger = logging.getLogger(__name__)

BRIEF_ID_PREFIX = "LUNANCE-BRIEF"
# Días hacia atrás que cubre el brief (el lunes alcanza el viernes).
PERIOD_DAYS = 3
MAX_ERROR_LENGTH = 500


@dataclass(frozen=True, slots=True)
class GenerationSettings:
    timezone: str
    max_assets: int


def brief_id_for(now: datetime) -> str:
    return f"{BRIEF_ID_PREFIX}-{now:%Y%m%d-%H%M}"


def _add_usage(a: BriefWriterUsage, b: BriefWriterUsage) -> BriefWriterUsage:
    return BriefWriterUsage(
        input_tokens=a.input_tokens + b.input_tokens,
        output_tokens=a.output_tokens + b.output_tokens,
        requests=a.requests + b.requests,
    )


class BriefGenerator:
    def __init__(
        self,
        *,
        writer: BriefWriter,
        run_repository: BriefGenerationRunRepository,
        holding_repository: SecurityHoldingRepository,
        instrument_repository: InstrumentRepository,
        valuer: HoldingValuer,
        upsert_handler: UpsertMarketBriefHandler,
        uow: AbstractUnitOfWork,
        settings: GenerationSettings,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._writer = writer
        self._runs = run_repository
        self._holdings = holding_repository
        self._instruments = instrument_repository
        self._valuer = valuer
        self._upsert = upsert_handler
        self._uow = uow
        self._settings = settings
        self._now = now

    async def run(self, run: BriefGenerationRun) -> BriefGenerationRun:
        """Ejecuta una corrida ya creada (en estado RUNNING) y guarda cómo terminó."""
        run = replace(run, model=self._writer.model_name)
        try:
            run = await self._generate(run)
        except BriefWriterConfigError as error:
            run = self._finish(
                run, BriefRunStatus.CONFIG_ERROR, str(error), error.usage
            )
            logger.error(
                "Brief generation misconfigured: %s",
                error,
                extra={"user_id": run.user_id, "run_uuid": run.uuid},
            )
        except BriefWriterError as error:
            run = self._finish(run, BriefRunStatus.FAILED, str(error), error.usage)
            logger.warning(
                "Brief generation failed: %s",
                error,
                extra={"user_id": run.user_id, "run_uuid": run.uuid},
            )
        except Exception:
            logger.exception("Brief generation crashed", extra={"user_id": run.user_id})
            await self._uow.rollback()
            run = self._finish(
                run, BriefRunStatus.FAILED, "Error interno al generar el brief"
            )
        async with self._uow:
            saved = await self._runs.update(run)
            await self._uow.commit()
        return saved

    def _finish(
        self,
        run: BriefGenerationRun,
        status: BriefRunStatus,
        error: str | None = None,
        usage: BriefWriterUsage | None = None,
    ) -> BriefGenerationRun:
        usage = usage or BriefWriterUsage()
        return replace(
            run,
            status=status,
            error=error[:MAX_ERROR_LENGTH] if error else None,
            finished_at=self._now(),
            input_tokens=run.input_tokens + usage.input_tokens,
            output_tokens=run.output_tokens + usage.output_tokens,
            requests=run.requests + usage.requests,
        )

    async def _select_assets(self, user_id: int) -> list[Instrument]:
        """Los valores que tiene el usuario, los de más peso primero, hasta el tope."""
        holdings = await self._holdings.list_for_user(user_id)
        if not holdings:
            return []
        instruments = await self._instruments.get_by_ids(
            list({h.instrument_id for h in holdings})
        )
        valuations = await self._valuer.value(holdings, instruments, self._now().date())
        weight: dict[int, Decimal] = {}
        for holding in holdings:
            value = valuations.get(holding.id or 0, {}).get("market_value_mxn")
            weight[holding.instrument_id] = weight.get(
                holding.instrument_id, Decimal(0)
            ) + (value or Decimal(0))
        ordered = sorted(
            instruments.values(),
            key=lambda i: (-weight.get(i.id or 0, Decimal(0)), i.symbol),
        )
        return ordered[: self._settings.max_assets]

    async def _write(self, request: BriefRequest):
        """Un reintento si el error es pasajero (límite de uso, 5xx, red)."""
        try:
            return await self._writer.write(request)
        except BriefWriterConfigError:
            raise
        except BriefWriterError as error:
            if not error.retryable:
                raise
            logger.info("Retrying brief generation after a transient error")
            try:
                return await self._writer.write(request)
            except BriefWriterError as second:
                second.usage = _add_usage(error.usage, second.usage)
                raise

    async def _generate(self, run: BriefGenerationRun) -> BriefGenerationRun:
        instruments = await self._select_assets(run.user_id)
        if not instruments:
            return self._finish(
                run, BriefRunStatus.SKIPPED, "Sin tenencias abiertas: no hay qué cubrir"
            )

        now = self._now().astimezone(ZoneInfo(self._settings.timezone))
        by_ticker = {i.symbol.upper(): i for i in instruments}
        request = BriefRequest(
            brief_id=brief_id_for(now),
            now=now,
            period_from=now.date() - timedelta(days=PERIOD_DAYS),
            period_to=now.date(),
            assets=tuple(
                BriefAssetRequest(ticker=ticker, name=i.name, market=i.market.value)
                for ticker, i in by_ticker.items()
            ),
        )
        run = replace(run, assets_requested=len(request.assets))

        result = await self._write(request)
        built = build_brief(request, result.draft, by_ticker)
        for note in built.notes:
            logger.info(
                "Brief draft adjusted: %s", note, extra={"user_id": run.user_id}
            )
        saved = await self._upsert.handle(
            UpsertMarketBriefCommand(
                user_id=run.user_id, brief_id=request.brief_id, payload=built.payload
            )
        )
        run = replace(run, brief_id=saved.brief.brief_id, model=result.model_name)
        return self._finish(run, BriefRunStatus.DONE, usage=result.usage)
