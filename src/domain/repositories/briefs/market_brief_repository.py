from abc import ABC, abstractmethod
from datetime import date

from domain.entities.briefs.market_brief import MarketBrief, MarketBriefSummary


class MarketBriefRepository(ABC):
    @abstractmethod
    async def upsert(self, brief: MarketBrief) -> tuple[MarketBrief, bool]:
        """Guarda el brief; si ya existe uno con el mismo `brief_id` lo reemplaza.

        Devuelve el brief guardado y si fue creado (False = reemplazado).
        """

    @abstractmethod
    async def get(self, user_id: int, brief_id: str) -> MarketBrief | None: ...

    @abstractmethod
    async def get_latest(self, user_id: int) -> MarketBrief | None:
        """El más reciente por fecha del brief y, a igual fecha, por hora de generación."""

    @abstractmethod
    async def list_summaries(
        self,
        user_id: int,
        *,
        from_date: date | None,
        to_date: date | None,
        limit: int,
        offset: int,
    ) -> list[MarketBriefSummary]:
        """Más recientes primero. No carga el contenido de los briefs."""

    @abstractmethod
    async def list_before(self, brief: MarketBrief, *, limit: int) -> list[MarketBrief]:
        """Los briefs del mismo usuario anteriores a `brief` (por fecha, hora de generación
        e id), con su contenido, el más reciente primero."""

    @abstractmethod
    async def list_since(self, since: date) -> list[MarketBrief]:
        """Briefs de todos los usuarios con fecha desde `since`, con su contenido."""

    @abstractmethod
    async def delete(self, user_id: int, brief_id: str) -> bool: ...
