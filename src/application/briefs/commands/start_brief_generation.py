"""Arranca una generación a mano: valida que se pueda y deja la corrida en RUNNING. La
generación en sí corre en segundo plano (tarda minutos)."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from application.briefs.generation.clock import start_of_local_day
from domain.entities.briefs.brief_generation import BriefGenerationRun
from domain.objects.enums import BriefRunStatus, BriefRunTrigger
from domain.repositories.briefs.brief_generation_repository import (
    BriefGenerationRunRepository,
)
from domain.repositories.unit_of_work import AbstractUnitOfWork
from shared.exceptions.domain import (
    BriefGenerationDisabledError,
    BriefGenerationInProgressError,
    BriefGenerationLimitError,
)


@dataclass
class StartBriefGenerationCommand:
    user_id: int


class StartBriefGenerationHandler:
    def __init__(
        self,
        *,
        run_repository: BriefGenerationRunRepository,
        uow: AbstractUnitOfWork,
        enabled: bool,
        daily_limit: int,
        timezone: str,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._runs = run_repository
        self._uow = uow
        self._enabled = enabled
        self._daily_limit = daily_limit
        self._timezone = timezone
        self._now = now

    async def handle(self, command: StartBriefGenerationCommand) -> BriefGenerationRun:
        if not self._enabled:
            raise BriefGenerationDisabledError()
        running = await self._runs.get_running(command.user_id)
        if running is not None:
            raise BriefGenerationInProgressError(str(running.uuid))
        now = self._now()
        day_start = start_of_local_day(now, self._timezone)
        used = await self._runs.count_since(
            command.user_id, BriefRunTrigger.MANUAL, day_start
        )
        if used >= self._daily_limit:
            next_day = day_start + timedelta(days=1)
            raise BriefGenerationLimitError(
                self._daily_limit, int((next_day - now).total_seconds())
            )
        async with self._uow:
            run = await self._runs.create(
                BriefGenerationRun(
                    id=None,
                    uuid=None,
                    user_id=command.user_id,
                    trigger=BriefRunTrigger.MANUAL,
                    status=BriefRunStatus.RUNNING,
                    started_at=now,
                )
            )
            await self._uow.commit()
        return run
