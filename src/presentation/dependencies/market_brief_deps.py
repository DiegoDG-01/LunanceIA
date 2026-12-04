from collections.abc import Awaitable, Callable

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from application.briefs.analysis.analyzer import BriefAnalyzer
from application.briefs.commands.delete_market_brief import DeleteMarketBriefHandler
from application.briefs.commands.set_brief_preference import SetBriefPreferenceHandler
from application.briefs.commands.start_brief_generation import (
    StartBriefGenerationHandler,
)
from application.briefs.commands.upsert_market_brief import UpsertMarketBriefHandler
from application.briefs.queries.brief_generation_queries import BriefGenerationQueries
from application.briefs.queries.get_brief_analysis import GetBriefAnalysisHandler
from application.briefs.queries.get_market_brief import (
    GetLatestMarketBriefHandler,
    GetMarketBriefHandler,
)
from application.briefs.queries.list_market_briefs import ListMarketBriefsHandler
from application.securities.services.valuation import HoldingValuer
from domain.repositories.unit_of_work import AbstractUnitOfWork
from infrastructure.config.settings import settings
from infrastructure.database.connection import get_db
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
from infrastructure.scheduler.brief_jobs import run_manual_brief_generation_job
from presentation.dependencies.repositories import (
    get_market_brief_repository,
    get_unit_of_work_repository,
)


def get_upsert_market_brief_handler(
    repo: SQLAlchemyMarketBriefRepository = Depends(get_market_brief_repository),
    uow: AbstractUnitOfWork = Depends(get_unit_of_work_repository),
) -> UpsertMarketBriefHandler:
    return UpsertMarketBriefHandler(repo, uow)


def get_delete_market_brief_handler(
    repo: SQLAlchemyMarketBriefRepository = Depends(get_market_brief_repository),
    uow: AbstractUnitOfWork = Depends(get_unit_of_work_repository),
) -> DeleteMarketBriefHandler:
    return DeleteMarketBriefHandler(repo, uow)


def get_market_brief_handler(
    repo: SQLAlchemyMarketBriefRepository = Depends(get_market_brief_repository),
) -> GetMarketBriefHandler:
    return GetMarketBriefHandler(repo)


def get_latest_market_brief_handler(
    repo: SQLAlchemyMarketBriefRepository = Depends(get_market_brief_repository),
) -> GetLatestMarketBriefHandler:
    return GetLatestMarketBriefHandler(repo)


def get_list_market_briefs_handler(
    repo: SQLAlchemyMarketBriefRepository = Depends(get_market_brief_repository),
) -> ListMarketBriefsHandler:
    return ListMarketBriefsHandler(repo)


def get_brief_analyzer(
    db: AsyncSession = Depends(get_db),
    repo: SQLAlchemyMarketBriefRepository = Depends(get_market_brief_repository),
    uow: AbstractUnitOfWork = Depends(get_unit_of_work_repository),
) -> BriefAnalyzer:
    prices = SQLAlchemyInstrumentPriceRepository(db)
    return BriefAnalyzer(
        brief_repository=repo,
        analysis_repository=SQLAlchemyBriefAnalysisRepository(db),
        holding_repository=SQLAlchemySecurityHoldingRepository(db),
        trade_repository=SQLAlchemySecurityTradeRepository(db),
        instrument_repository=SQLAlchemyInstrumentRepository(db),
        price_repository=prices,
        valuer=HoldingValuer(
            price_repository=prices,
            fx_repository=SQLAlchemyExchangeRateRepository(db),
        ),
        uow=uow,
    )


def get_brief_analysis_handler(
    repo: SQLAlchemyMarketBriefRepository = Depends(get_market_brief_repository),
    analyzer: BriefAnalyzer = Depends(get_brief_analyzer),
) -> GetBriefAnalysisHandler:
    return GetBriefAnalysisHandler(
        brief_repository=repo, analyzer=analyzer, timezone=settings.BRIEF_TIMEZONE
    )


BriefGenerationRunner = Callable[[int, str], Awaitable[None]]


def get_brief_generation_runner() -> BriefGenerationRunner:
    """Genera en segundo plano después de `POST /briefs/generate/`."""
    return run_manual_brief_generation_job


def get_start_brief_generation_handler(
    db: AsyncSession = Depends(get_db),
    uow: AbstractUnitOfWork = Depends(get_unit_of_work_repository),
) -> StartBriefGenerationHandler:
    return StartBriefGenerationHandler(
        run_repository=SQLAlchemyBriefGenerationRunRepository(db),
        uow=uow,
        enabled=settings.BRIEF_GENERATION_ENABLED,
        daily_limit=settings.BRIEF_MANUAL_DAILY_LIMIT,
        timezone=settings.BRIEF_TIMEZONE,
    )


def get_set_brief_preference_handler(
    db: AsyncSession = Depends(get_db),
    uow: AbstractUnitOfWork = Depends(get_unit_of_work_repository),
) -> SetBriefPreferenceHandler:
    return SetBriefPreferenceHandler(
        repository=SQLAlchemyBriefPreferenceRepository(db),
        uow=uow,
        server_enabled=settings.BRIEF_GENERATION_ENABLED,
    )


def get_brief_generation_queries(
    db: AsyncSession = Depends(get_db),
) -> BriefGenerationQueries:
    return BriefGenerationQueries(
        preference_repository=SQLAlchemyBriefPreferenceRepository(db),
        run_repository=SQLAlchemyBriefGenerationRunRepository(db),
        server_enabled=settings.BRIEF_GENERATION_ENABLED,
    )
