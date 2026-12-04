from dataclasses import dataclass

from domain.entities.briefs.brief_generation import BriefGenerationRun, BriefPreference
from domain.repositories.briefs.brief_generation_repository import (
    BriefGenerationRunRepository,
    BriefPreferenceRepository,
)
from shared.exceptions.domain import BriefGenerationRunNotFoundError


@dataclass(frozen=True, slots=True)
class BriefPreferenceView:
    preference: BriefPreference
    # Si el servidor tiene la generación configurada (si no, activarla no hace nada).
    server_enabled: bool


class BriefGenerationQueries:
    def __init__(
        self,
        *,
        preference_repository: BriefPreferenceRepository,
        run_repository: BriefGenerationRunRepository,
        server_enabled: bool,
    ) -> None:
        self._preferences = preference_repository
        self._runs = run_repository
        self._server_enabled = server_enabled

    async def preference(self, user_id: int) -> BriefPreferenceView:
        preference = await self._preferences.get(user_id) or BriefPreference(
            user_id=user_id
        )
        return BriefPreferenceView(
            preference=preference, server_enabled=self._server_enabled
        )

    async def list_runs(
        self, user_id: int, *, limit: int, offset: int
    ) -> list[BriefGenerationRun]:
        return await self._runs.list_for_user(user_id, limit=limit, offset=offset)

    async def get_run(self, user_id: int, run_uuid: str) -> BriefGenerationRun:
        run = await self._runs.get_by_uuid(user_id, run_uuid)
        if run is None:
            raise BriefGenerationRunNotFoundError(run_uuid)
        return run
