from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from domain.entities.briefs.brief_analysis import BriefAnalysis
from domain.repositories.briefs.brief_analysis_repository import (
    BriefAnalysisRepository,
)
from infrastructure.database.models.brief_analysis import BriefAnalysisModel


class SQLAlchemyBriefAnalysisRepository(BriefAnalysisRepository):
    def __init__(self, db: AsyncSession):
        self.db = db

    @staticmethod
    def _to_entity(model: BriefAnalysisModel) -> BriefAnalysis:
        return BriefAnalysis(
            id=model.id,
            user_id=model.user_id,
            market_brief_id=model.market_brief_id,
            status=model.status,
            method_version=model.method_version,
            payload_hash=model.payload_hash,
            prices_as_of=model.prices_as_of,
            result=model.result,
            error=model.error,
            attempts=model.attempts,
            computed_at=model.computed_at,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    async def get_for_brief(self, market_brief_id: int) -> BriefAnalysis | None:
        result = await self.db.execute(
            select(BriefAnalysisModel).where(
                BriefAnalysisModel.market_brief_id == market_brief_id
            )
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def save(self, analysis: BriefAnalysis) -> BriefAnalysis:
        result = await self.db.execute(
            select(BriefAnalysisModel).where(
                BriefAnalysisModel.market_brief_id == analysis.market_brief_id
            )
        )
        model = result.scalar_one_or_none()
        if model is None:
            model = BriefAnalysisModel(
                user_id=analysis.user_id, market_brief_id=analysis.market_brief_id
            )
            self.db.add(model)
        model.status = analysis.status
        model.method_version = analysis.method_version
        model.payload_hash = analysis.payload_hash
        model.prices_as_of = analysis.prices_as_of
        model.result = analysis.result
        model.error = analysis.error
        model.attempts = analysis.attempts
        model.computed_at = analysis.computed_at
        await self.db.flush()
        await self.db.refresh(model)
        return self._to_entity(model)
