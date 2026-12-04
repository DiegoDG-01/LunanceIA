from abc import ABC, abstractmethod
from datetime import datetime

from domain.entities.briefs.brief_generation import BriefGenerationRun, BriefPreference
from domain.objects.enums import BriefRunTrigger


class BriefPreferenceRepository(ABC):
    @abstractmethod
    async def get(self, user_id: int) -> BriefPreference | None: ...

    @abstractmethod
    async def save(self, preference: BriefPreference) -> BriefPreference: ...

    @abstractmethod
    async def list_enabled_user_ids(self) -> list[int]: ...


class BriefGenerationRunRepository(ABC):
    @abstractmethod
    async def create(self, run: BriefGenerationRun) -> BriefGenerationRun: ...

    @abstractmethod
    async def update(self, run: BriefGenerationRun) -> BriefGenerationRun: ...

    @abstractmethod
    async def get_by_uuid(
        self, user_id: int, run_uuid: str
    ) -> BriefGenerationRun | None: ...

    @abstractmethod
    async def list_for_user(
        self, user_id: int, *, limit: int, offset: int
    ) -> list[BriefGenerationRun]:
        """Las más recientes primero."""

    @abstractmethod
    async def get_running(self, user_id: int) -> BriefGenerationRun | None: ...

    @abstractmethod
    async def count_since(
        self, user_id: int, trigger: BriefRunTrigger, since: datetime
    ) -> int:
        """Corridas del usuario con ese disparador desde `since` (sin contar SKIPPED)."""

    @abstractmethod
    async def has_scheduled_since(self, user_id: int, since: datetime) -> bool:
        """True si ya hubo una corrida programada que no falló desde `since`."""

    @abstractmethod
    async def fail_running(self, before: datetime, error: str) -> int:
        """Marca como FAILED las corridas RUNNING que empezaron antes de `before`
        (huérfanas tras un reinicio). Devuelve cuántas."""
