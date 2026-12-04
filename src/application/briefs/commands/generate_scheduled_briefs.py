"""Job: genera el brief del día a cada usuario que lo pidió."""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from application.briefs.generation.clock import start_of_local_day
from application.briefs.generation.generator import BriefGenerator
from domain.entities.briefs.brief_generation import BriefGenerationRun
from domain.objects.enums import BriefRunStatus, BriefRunTrigger
from domain.repositories.briefs.brief_generation_repository import (
    BriefGenerationRunRepository,
    BriefPreferenceRepository,
)
from domain.repositories.unit_of_work import AbstractUnitOfWork

logger = logging.getLogger(__name__)


@dataclass
class GenerateScheduledBriefsStats:
    users: int = 0
    done: int = 0
    skipped: int = 0
    failed: int = 0
    already_done: int = 0


class GenerateScheduledBriefsHandler:
    def __init__(
        self,
        *,
        preference_repository: BriefPreferenceRepository,
        run_repository: BriefGenerationRunRepository,
        generator_factory: Callable[[], BriefGenerator],
        uow: AbstractUnitOfWork,
        timezone: str,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._preferences = preference_repository
        self._runs = run_repository
        self._generator_factory = generator_factory
        self._uow = uow
        self._timezone = timezone
        self._now = now

    async def handle(self) -> GenerateScheduledBriefsStats:
        """Uno por uno (no en paralelo): cuida el límite de uso del proveedor. Si el
        usuario ya tiene el brief programado de hoy, o una generación en curso, se salta:
        así un reinicio o un disparo atrasado no paga dos veces."""
        stats = GenerateScheduledBriefsStats()
        user_ids = await self._preferences.list_enabled_user_ids()
        stats.users = len(user_ids)
        generator = self._generator_factory()
        for user_id in user_ids:
            now = self._now()
            day_start = start_of_local_day(now, self._timezone)
            if await self._runs.has_scheduled_since(
                user_id, day_start
            ) or await self._runs.get_running(user_id):
                stats.already_done += 1
                continue
            async with self._uow:
                run = await self._runs.create(
                    BriefGenerationRun(
                        id=None,
                        uuid=None,
                        user_id=user_id,
                        trigger=BriefRunTrigger.SCHEDULED,
                        status=BriefRunStatus.RUNNING,
                        started_at=now,
                    )
                )
                await self._uow.commit()
            finished = await generator.run(run)
            match finished.status:
                case BriefRunStatus.DONE:
                    stats.done += 1
                case BriefRunStatus.SKIPPED:
                    stats.skipped += 1
                case _:
                    stats.failed += 1
        return stats
