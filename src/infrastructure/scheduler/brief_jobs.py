"""Job de briefs de mercado: mantiene al día el análisis de los briefs recientes."""

import logging
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from application.briefs.analysis.analyzer import BriefAnalyzer
from application.briefs.commands.analyze_recent_briefs import (
    AnalyzeRecentBriefsCommand,
    AnalyzeRecentBriefsHandler,
)
from application.briefs.commands.generate_scheduled_briefs import (
    GenerateScheduledBriefsHandler,
)
from application.briefs.commands.upsert_market_brief import UpsertMarketBriefHandler
from application.briefs.generation.generator import BriefGenerator, GenerationSettings
from application.interfaces.brief_writer import BriefWriter
from application.securities.services.valuation import HoldingValuer
from infrastructure.config.settings import settings
from infrastructure.database.connection import AsyncSessionLocal
from infrastructure.database.repositories.sqlalchemy_brief_analysis_repository import (
    SQLAlchemyBriefAnalysisRepository,
)
from infrastructure.database.repositories.sqlalchemy_brief_generation_repository import (
    SQLAlchemyBriefGenerationRunRepository,
    SQLAlchemyBriefPreferenceRepository,
)
from infrastructure.database.repositories.sqlalchemy_instrument_repository import (
    SQLAlchemyInstrumentRepository,
)
from infrastructure.database.repositories.sqlalchemy_market_brief_repository import (
    SQLAlchemyMarketBriefRepository,
)
from infrastructure.database.repositories.sqlalchemy_price_repository import (
    SQLAlchemyExchangeRateRepository,
    SQLAlchemyInstrumentPriceRepository,
)
from infrastructure.database.repositories.sqlalchemy_trade_repository import (
    SQLAlchemySecurityHoldingRepository,
    SQLAlchemySecurityTradeRepository,
)
from infrastructure.database.repositories.sqlalchemy_unit_of_work import (
    SQLAlchemyUnitOfWork,
)
from infrastructure.external_services.agents.brief_writer import build_brief_writer

logger = logging.getLogger(__name__)


def build_brief_analyzer(db: AsyncSession) -> BriefAnalyzer:
    prices = SQLAlchemyInstrumentPriceRepository(db)
    return BriefAnalyzer(
        brief_repository=SQLAlchemyMarketBriefRepository(db),
        analysis_repository=SQLAlchemyBriefAnalysisRepository(db),
        holding_repository=SQLAlchemySecurityHoldingRepository(db),
        trade_repository=SQLAlchemySecurityTradeRepository(db),
        instrument_repository=SQLAlchemyInstrumentRepository(db),
        price_repository=prices,
        valuer=HoldingValuer(
            price_repository=prices,
            fx_repository=SQLAlchemyExchangeRateRepository(db),
        ),
        uow=SQLAlchemyUnitOfWork(db),
    )


async def analyze_recent_briefs_job() -> None:
    """Analiza los briefs de la última semana que lo necesiten. No depende de una hora
    fija: si el servidor estuvo apagado, la siguiente vuelta recoge lo pendiente."""
    async with AsyncSessionLocal() as db:
        try:
            handler = AnalyzeRecentBriefsHandler(
                brief_repository=SQLAlchemyMarketBriefRepository(db),
                analyzer_factory=lambda: build_brief_analyzer(db),
            )
            stats = await handler.handle(
                AnalyzeRecentBriefsCommand(today=datetime.now(UTC).date())
            )
            if stats.briefs:
                logger.info(
                    "Brief analysis sweep finished",
                    extra={
                        "briefs": stats.briefs,
                        "done": stats.done,
                        "unsupported": stats.unsupported,
                        "failed": stats.failed,
                        "errors": stats.errors,
                    },
                )
        except Exception:
            await db.rollback()
            logger.exception("Error running brief analysis job")


def build_brief_generator(
    db: AsyncSession, writer: BriefWriter | None = None
) -> BriefGenerator:
    prices = SQLAlchemyInstrumentPriceRepository(db)
    uow = SQLAlchemyUnitOfWork(db)
    return BriefGenerator(
        writer=writer or build_brief_writer(),
        run_repository=SQLAlchemyBriefGenerationRunRepository(db),
        holding_repository=SQLAlchemySecurityHoldingRepository(db),
        instrument_repository=SQLAlchemyInstrumentRepository(db),
        valuer=HoldingValuer(
            price_repository=prices,
            fx_repository=SQLAlchemyExchangeRateRepository(db),
        ),
        upsert_handler=UpsertMarketBriefHandler(
            SQLAlchemyMarketBriefRepository(db), uow
        ),
        uow=uow,
        settings=GenerationSettings(
            timezone=settings.BRIEF_TIMEZONE, max_assets=settings.BRIEF_MAX_ASSETS
        ),
    )


async def generate_scheduled_briefs_job() -> None:
    """Genera el brief del día a los usuarios que lo activaron."""
    async with AsyncSessionLocal() as db:
        try:
            handler = GenerateScheduledBriefsHandler(
                preference_repository=SQLAlchemyBriefPreferenceRepository(db),
                run_repository=SQLAlchemyBriefGenerationRunRepository(db),
                generator_factory=lambda: build_brief_generator(db),
                uow=SQLAlchemyUnitOfWork(db),
                timezone=settings.BRIEF_TIMEZONE,
            )
            stats = await handler.handle()
            logger.info(
                "Scheduled brief generation finished",
                extra={
                    "users": stats.users,
                    "done": stats.done,
                    "skipped": stats.skipped,
                    "failed": stats.failed,
                    "already_done": stats.already_done,
                },
            )
        except Exception:
            await db.rollback()
            logger.exception("Error running scheduled brief generation")


async def run_manual_brief_generation_job(user_id: int, run_uuid: str) -> None:
    """Después de `POST /briefs/generate/` (en `BackgroundTasks`, con su propia sesión: la
    de la petición ya se cerró)."""
    async with AsyncSessionLocal() as db:
        try:
            runs = SQLAlchemyBriefGenerationRunRepository(db)
            run = await runs.get_by_uuid(user_id, run_uuid)
            if run is None:
                logger.warning(
                    "Manual brief generation run not found",
                    extra={"user_id": user_id, "run_uuid": run_uuid},
                )
                return
            await build_brief_generator(db).run(run)
        except Exception:
            await db.rollback()
            logger.exception(
                "Error running manual brief generation",
                extra={"user_id": user_id, "run_uuid": run_uuid},
            )


async def fail_orphan_brief_runs() -> None:
    """Al arrancar: una corrida que quedó RUNNING se cortó con el reinicio (con una sola
    instancia, nadie más puede estar ejecutándola)."""
    async with AsyncSessionLocal() as db:
        try:
            count = await SQLAlchemyBriefGenerationRunRepository(db).fail_running(
                datetime.now(UTC), "Se interrumpió por un reinicio del servidor"
            )
            await db.commit()
            if count:
                logger.warning(
                    "Orphan brief runs marked as failed", extra={"runs": count}
                )
        except Exception:
            await db.rollback()
            logger.exception("Error failing orphan brief runs")
