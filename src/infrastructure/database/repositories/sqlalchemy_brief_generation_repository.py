from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from domain.entities.briefs.brief_generation import BriefGenerationRun, BriefPreference
from domain.objects.enums import BriefRunStatus, BriefRunTrigger
from domain.repositories.briefs.brief_generation_repository import (
    BriefGenerationRunRepository,
    BriefPreferenceRepository,
)
from infrastructure.database.models.brief_generation import (
    BriefGenerationRunModel,
    BriefPreferenceModel,
)


class SQLAlchemyBriefPreferenceRepository(BriefPreferenceRepository):
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get(self, user_id: int) -> BriefPreference | None:
        model = await self.db.get(BriefPreferenceModel, user_id)
        if model is None:
            return None
        return BriefPreference(
            user_id=model.user_id,
            generation_enabled=model.generation_enabled,
            updated_at=model.updated_at,
        )

    async def save(self, preference: BriefPreference) -> BriefPreference:
        model = await self.db.get(BriefPreferenceModel, preference.user_id)
        if model is None:
            model = BriefPreferenceModel(user_id=preference.user_id)
            self.db.add(model)
        model.generation_enabled = preference.generation_enabled
        await self.db.flush()
        await self.db.refresh(model)
        return BriefPreference(
            user_id=model.user_id,
            generation_enabled=model.generation_enabled,
            updated_at=model.updated_at,
        )

    async def list_enabled_user_ids(self) -> list[int]:
        result = await self.db.execute(
            select(BriefPreferenceModel.user_id)
            .where(BriefPreferenceModel.generation_enabled.is_(True))
            .order_by(BriefPreferenceModel.user_id)
        )
        return list(result.scalars().all())


_RUN_FIELDS = (
    "status",
    "finished_at",
    "brief_id",
    "model",
    "assets_requested",
    "input_tokens",
    "output_tokens",
    "requests",
    "error",
)


class SQLAlchemyBriefGenerationRunRepository(BriefGenerationRunRepository):
    def __init__(self, db: AsyncSession):
        self.db = db

    @staticmethod
    def _to_entity(model: BriefGenerationRunModel) -> BriefGenerationRun:
        return BriefGenerationRun(
            id=model.id,
            uuid=model.uuid,
            user_id=model.user_id,
            trigger=model.trigger,
            status=model.status,
            started_at=model.started_at,
            finished_at=model.finished_at,
            brief_id=model.brief_id,
            model=model.model,
            assets_requested=model.assets_requested,
            input_tokens=model.input_tokens,
            output_tokens=model.output_tokens,
            requests=model.requests,
            error=model.error,
        )

    async def create(self, run: BriefGenerationRun) -> BriefGenerationRun:
        model = BriefGenerationRunModel(
            user_id=run.user_id,
            trigger=run.trigger,
            status=run.status,
            started_at=run.started_at,
        )
        for name in _RUN_FIELDS:
            setattr(model, name, getattr(run, name))
        self.db.add(model)
        await self.db.flush()
        await self.db.refresh(model)
        return self._to_entity(model)

    async def update(self, run: BriefGenerationRun) -> BriefGenerationRun:
        model = await self.db.get(BriefGenerationRunModel, run.id)
        if model is None:
            raise LookupError(f"Brief generation run {run.id} not found")
        for name in _RUN_FIELDS:
            setattr(model, name, getattr(run, name))
        await self.db.flush()
        return self._to_entity(model)

    async def get_by_uuid(
        self, user_id: int, run_uuid: str
    ) -> BriefGenerationRun | None:
        result = await self.db.execute(
            select(BriefGenerationRunModel).where(
                BriefGenerationRunModel.user_id == user_id,
                BriefGenerationRunModel.uuid == run_uuid,
            )
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def list_for_user(
        self, user_id: int, *, limit: int, offset: int
    ) -> list[BriefGenerationRun]:
        result = await self.db.execute(
            select(BriefGenerationRunModel)
            .where(BriefGenerationRunModel.user_id == user_id)
            .order_by(
                BriefGenerationRunModel.started_at.desc(),
                BriefGenerationRunModel.id.desc(),
            )
            .limit(limit)
            .offset(offset)
        )
        return [self._to_entity(m) for m in result.scalars().all()]

    async def get_running(self, user_id: int) -> BriefGenerationRun | None:
        result = await self.db.execute(
            select(BriefGenerationRunModel)
            .where(
                BriefGenerationRunModel.user_id == user_id,
                BriefGenerationRunModel.status == BriefRunStatus.RUNNING,
            )
            .order_by(BriefGenerationRunModel.started_at.desc())
            .limit(1)
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def count_since(
        self, user_id: int, trigger: BriefRunTrigger, since: datetime
    ) -> int:
        result = await self.db.scalar(
            select(func.count()).where(
                BriefGenerationRunModel.user_id == user_id,
                BriefGenerationRunModel.trigger == trigger,
                BriefGenerationRunModel.started_at >= since,
                BriefGenerationRunModel.status != BriefRunStatus.SKIPPED,
            )
        )
        return int(result or 0)

    async def has_scheduled_since(self, user_id: int, since: datetime) -> bool:
        result = await self.db.scalar(
            select(func.count()).where(
                BriefGenerationRunModel.user_id == user_id,
                BriefGenerationRunModel.trigger == BriefRunTrigger.SCHEDULED,
                BriefGenerationRunModel.started_at >= since,
                BriefGenerationRunModel.status != BriefRunStatus.FAILED,
            )
        )
        return bool(result)

    async def fail_running(self, before: datetime, error: str) -> int:
        result = await self.db.execute(
            update(BriefGenerationRunModel)
            .where(
                BriefGenerationRunModel.status == BriefRunStatus.RUNNING,
                BriefGenerationRunModel.started_at < before,
            )
            .values(status=BriefRunStatus.FAILED, error=error, finished_at=before)
        )
        return result.rowcount or 0
