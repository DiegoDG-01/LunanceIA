from abc import ABC, abstractmethod

from domain.entities.briefs.brief_analysis import BriefAnalysis


class BriefAnalysisRepository(ABC):
    @abstractmethod
    async def get_for_brief(self, market_brief_id: int) -> BriefAnalysis | None: ...

    @abstractmethod
    async def save(self, analysis: BriefAnalysis) -> BriefAnalysis:
        """Crea o reemplaza el análisis del brief (hay uno por brief)."""
