from dataclasses import dataclass

from domain.entities.briefs.brief_generation import BriefPreference
from domain.repositories.briefs.brief_generation_repository import (
    BriefPreferenceRepository,
)
from domain.repositories.unit_of_work import AbstractUnitOfWork
from shared.exceptions.domain import BriefGenerationDisabledError


@dataclass
class SetBriefPreferenceCommand:
    user_id: int
    generation_enabled: bool


class SetBriefPreferenceHandler:
    def __init__(
        self,
        *,
        repository: BriefPreferenceRepository,
        uow: AbstractUnitOfWork,
        server_enabled: bool,
    ) -> None:
        self._preferences = repository
        self._uow = uow
        self._server_enabled = server_enabled

    @property
    def server_enabled(self) -> bool:
        return self._server_enabled

    async def handle(self, command: SetBriefPreferenceCommand) -> BriefPreference:
        # Apagarla siempre se puede; encenderla solo si el servidor la tiene configurada.
        if command.generation_enabled and not self._server_enabled:
            raise BriefGenerationDisabledError()
        async with self._uow:
            saved = await self._preferences.save(
                BriefPreference(
                    user_id=command.user_id,
                    generation_enabled=command.generation_enabled,
                )
            )
            await self._uow.commit()
        return saved
