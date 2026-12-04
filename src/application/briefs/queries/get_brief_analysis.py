"""Consulta el análisis de un brief (o del más reciente).

Si el brief todavía no tiene análisis, o ya no corresponde, se calcula en ese momento: el
job normalmente se adelanta, pero un brief recién subido o uno viejo no tienen por qué
esperar.

Lo único que depende del día en que se consulta es si el brief está desactualizado: eso se
agrega aquí y no se guarda. Un brief viejo baja un nivel la confianza de cada activo.
"""

import copy
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from application.briefs.analysis.analyzer import BriefAnalyzer
from application.briefs.analysis.engine import business_days_between
from application.briefs.analysis.scoring import Confidence, downgrade
from application.briefs.analysis.warnings import AnalysisWarning, WarningCode
from domain.entities.briefs.brief_analysis import BriefAnalysis
from domain.entities.briefs.market_brief import MarketBrief
from domain.repositories.briefs.market_brief_repository import MarketBriefRepository
from shared.exceptions.domain import MarketBriefNotFoundError

# Ayer (o el viernes, si hoy es lunes) todavía cuenta como al día: el brief de hoy puede
# no haberse generado aún.
STALE_BRIEF_BUSINESS_DAYS = 1


@dataclass
class GetBriefAnalysisQuery:
    user_id: int
    # None: el brief más reciente.
    brief_id: str | None = None


@dataclass(frozen=True, slots=True)
class BriefAnalysisView:
    brief: MarketBrief
    analysis: BriefAnalysis
    brief_stale: bool
    result: dict[str, Any] | None


def _apply_staleness(
    result: dict[str, Any], brief_date: date, today: date
) -> dict[str, Any]:
    adjusted = copy.deepcopy(result)
    for asset in adjusted.get("assets", []):
        asset["confidence"] = downgrade(Confidence(asset["confidence"])).value
    adjusted.setdefault("warnings", []).append(
        AnalysisWarning(
            WarningCode.BRIEF_STALE,
            f"El brief es del {brief_date.isoformat()} y hoy es {today.isoformat()}: "
            "la confianza bajó un nivel",
        ).to_dict()
    )
    return adjusted


class GetBriefAnalysisHandler:
    def __init__(
        self,
        *,
        brief_repository: MarketBriefRepository,
        analyzer: BriefAnalyzer,
        timezone: str,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._briefs = brief_repository
        self._analyzer = analyzer
        self._timezone = ZoneInfo(timezone)
        self._now = now

    async def handle(self, query: GetBriefAnalysisQuery) -> BriefAnalysisView:
        if query.brief_id is None:
            brief = await self._briefs.get_latest(query.user_id)
        else:
            brief = await self._briefs.get(query.user_id, query.brief_id)
        if brief is None:
            raise MarketBriefNotFoundError(query.brief_id)

        analysis = await self._analyzer.ensure(brief)
        today = self._now().astimezone(self._timezone).date()
        stale = (
            business_days_between(brief.brief_date, today) > STALE_BRIEF_BUSINESS_DAYS
        )
        result = analysis.result
        if result is not None and stale:
            result = _apply_staleness(result, brief.brief_date, today)
        return BriefAnalysisView(
            brief=brief, analysis=analysis, brief_stale=stale, result=result
        )
