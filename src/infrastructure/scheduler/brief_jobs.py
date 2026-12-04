"""Job de briefs de mercado: mantiene al día el análisis de los briefs recientes."""

import logging
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from application.briefs.analysis.analyzer import BriefAnalyzer
from application.briefs.commands.analyze_recent_briefs import (
    AnalyzeRecentBriefsCommand,
    AnalyzeRecentBriefsHandler,
)
from application.securities.services.valuation import HoldingValuer
from infrastructure.database.connection import AsyncSessionLocal
from infrastructure.database.repositories.sqlalchemy_brief_analysis_repository import (
    SQLAlchemyBriefAnalysisRepository,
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
