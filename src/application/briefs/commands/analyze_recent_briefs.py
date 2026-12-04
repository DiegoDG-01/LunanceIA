"""Job: mantiene al día el análisis de los briefs recientes de todos los usuarios."""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta

from application.briefs.analysis.analyzer import BriefAnalyzer
from domain.entities.briefs.market_brief import MarketBrief
from domain.objects.enums import BriefAnalysisStatus
from domain.repositories.briefs.market_brief_repository import MarketBriefRepository

logger = logging.getLogger(__name__)

# Más atrás no se revisan solos: se calculan cuando alguien los consulta.
RECENT_DAYS = 7


@dataclass
class AnalyzeRecentBriefsCommand:
    today: date


@dataclass
class AnalyzeRecentBriefsStats:
    briefs: int = 0
    done: int = 0
    unsupported: int = 0
    failed: int = 0
    errors: int = 0


def _sort_key(brief: MarketBrief) -> tuple:
    return (brief.brief_date, brief.generated_at, brief.id or 0)


class AnalyzeRecentBriefsHandler:
    def __init__(
        self,
        *,
        brief_repository: MarketBriefRepository,
        analyzer_factory: Callable[[], BriefAnalyzer],
    ) -> None:
        self._briefs = brief_repository
        self._analyzer_factory = analyzer_factory

    async def handle(
        self, command: AnalyzeRecentBriefsCommand
    ) -> AnalyzeRecentBriefsStats:
        """Analiza los briefs de los últimos días que no tienen análisis o cuyo análisis ya
        no corresponde. El más reciente de cada usuario se recalcula siempre (precios
        corregidos, operaciones nuevas) y solo se guarda si cambió."""
        briefs = await self._briefs.list_since(
            command.today - timedelta(days=RECENT_DAYS)
        )
        latest: dict[int, MarketBrief] = {}
        for brief in briefs:
            current = latest.get(brief.user_id)
            if current is None or _sort_key(brief) > _sort_key(current):
                latest[brief.user_id] = brief

        stats = AnalyzeRecentBriefsStats(briefs=len(briefs))
        analyzer = self._analyzer_factory()
        for brief in briefs:
            try:
                analysis = await analyzer.ensure(
                    brief, refresh=latest[brief.user_id] is brief
                )
            except Exception:
                stats.errors += 1
                logger.exception(
                    "Error saving brief analysis",
                    extra={"user_id": brief.user_id, "brief_id": brief.brief_id},
                )
                continue
            match analysis.status:
                case BriefAnalysisStatus.DONE:
                    stats.done += 1
                case BriefAnalysisStatus.UNSUPPORTED_SCHEMA:
                    stats.unsupported += 1
                case BriefAnalysisStatus.FAILED:
                    stats.failed += 1
        return stats
