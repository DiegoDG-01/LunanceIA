from dataclasses import dataclass

from domain.repositories.briefs.market_brief_repository import MarketBriefRepository
from domain.repositories.unit_of_work import AbstractUnitOfWork
from shared.exceptions.domain import MarketBriefNotFoundError


@dataclass
class DeleteMarketBriefCommand:
    user_id: int
    brief_id: str


class DeleteMarketBriefHandler:
    def __init__(self, repository: MarketBriefRepository, uow: AbstractUnitOfWork):
        self.repository = repository
        self.uow = uow

    async def handle(self, command: DeleteMarketBriefCommand) -> None:
        async with self.uow:
            deleted = await self.repository.delete(command.user_id, command.brief_id)
            if not deleted:
                raise MarketBriefNotFoundError(command.brief_id)
            await self.uow.commit()
