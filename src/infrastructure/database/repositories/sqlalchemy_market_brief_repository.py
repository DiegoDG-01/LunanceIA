from datetime import date

from sqlalchemy import and_, delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from domain.entities.briefs.market_brief import MarketBrief, MarketBriefSummary
from domain.repositories.briefs.market_brief_repository import MarketBriefRepository
from infrastructure.database.models.market_brief import MarketBriefModel


class SQLAlchemyMarketBriefRepository(MarketBriefRepository):
    def __init__(self, db: AsyncSession):
        self.db = db

    @staticmethod
    def _to_summary(model: MarketBriefModel) -> MarketBriefSummary:
        return MarketBriefSummary(
            id=model.id,
            user_id=model.user_id,
            brief_id=model.brief_id,
            brief_date=model.brief_date,
            generated_at=model.generated_at,
            schema_version=model.schema_version,
            portfolio_max_priority=model.portfolio_max_priority,
            counts=model.counts,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    @classmethod
    def _to_entity(cls, model: MarketBriefModel) -> MarketBrief:
        return MarketBrief(**vars(cls._to_summary(model)), payload=model.payload)

    async def upsert(self, brief: MarketBrief) -> tuple[MarketBrief, bool]:
        result = await self.db.execute(
            select(MarketBriefModel).where(
                MarketBriefModel.user_id == brief.user_id,
                MarketBriefModel.brief_id == brief.brief_id,
            )
        )
        model = result.scalar_one_or_none()
        created = model is None
        if model is None:
            model = MarketBriefModel(user_id=brief.user_id, brief_id=brief.brief_id)
            self.db.add(model)
        model.brief_date = brief.brief_date
        model.generated_at = brief.generated_at
        model.schema_version = brief.schema_version
        model.portfolio_max_priority = brief.portfolio_max_priority
        model.counts = brief.counts
        model.payload = brief.payload
        await self.db.flush()
        await self.db.refresh(model)
        return self._to_entity(model), created

    async def get(self, user_id: int, brief_id: str) -> MarketBrief | None:
        result = await self.db.execute(
            select(MarketBriefModel).where(
                MarketBriefModel.user_id == user_id,
                MarketBriefModel.brief_id == brief_id,
            )
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def get_latest(self, user_id: int) -> MarketBrief | None:
        result = await self.db.execute(
            select(MarketBriefModel)
            .where(MarketBriefModel.user_id == user_id)
            .order_by(
                MarketBriefModel.brief_date.desc(),
                MarketBriefModel.generated_at.desc(),
                MarketBriefModel.id.desc(),
            )
            .limit(1)
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def list_summaries(
        self,
        user_id: int,
        *,
        from_date: date | None,
        to_date: date | None,
        limit: int,
        offset: int,
    ) -> list[MarketBriefSummary]:
        stmt = (
            select(MarketBriefModel)
            .options(defer(MarketBriefModel.payload))
            .where(MarketBriefModel.user_id == user_id)
        )
        if from_date is not None:
            stmt = stmt.where(MarketBriefModel.brief_date >= from_date)
        if to_date is not None:
            stmt = stmt.where(MarketBriefModel.brief_date <= to_date)
        stmt = (
            stmt.order_by(
                MarketBriefModel.brief_date.desc(),
                MarketBriefModel.generated_at.desc(),
                MarketBriefModel.id.desc(),
            )
            .limit(limit)
            .offset(offset)
        )
        result = await self.db.execute(stmt)
        return [self._to_summary(model) for model in result.scalars().all()]

    async def list_before(self, brief: MarketBrief, *, limit: int) -> list[MarketBrief]:
        m = MarketBriefModel
        result = await self.db.execute(
            select(m)
            .where(
                m.user_id == brief.user_id,
                or_(
                    m.brief_date < brief.brief_date,
                    and_(
                        m.brief_date == brief.brief_date,
                        or_(
                            m.generated_at < brief.generated_at,
                            and_(m.generated_at == brief.generated_at, m.id < brief.id),
                        ),
                    ),
                ),
            )
            .order_by(m.brief_date.desc(), m.generated_at.desc(), m.id.desc())
            .limit(limit)
        )
        return [self._to_entity(model) for model in result.scalars().all()]

    async def list_since(self, since: date) -> list[MarketBrief]:
        m = MarketBriefModel
        result = await self.db.execute(
            select(m)
            .where(m.brief_date >= since)
            .order_by(m.user_id, m.brief_date, m.generated_at, m.id)
        )
        return [self._to_entity(model) for model in result.scalars().all()]

    async def delete(self, user_id: int, brief_id: str) -> bool:
        result = await self.db.execute(
            delete(MarketBriefModel).where(
                MarketBriefModel.user_id == user_id,
                MarketBriefModel.brief_id == brief_id,
            )
        )
        return result.rowcount > 0
