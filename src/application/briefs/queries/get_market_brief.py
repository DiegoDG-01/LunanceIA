from dataclasses import dataclass

from domain.entities.briefs.market_brief import MarketBrief
from domain.repositories.briefs.market_brief_repository import MarketBriefRepository
from shared.exceptions.domain import MarketBriefNotFoundError


@dataclass
class GetMarketBriefQuery:
    user_id: int
    brief_id: str


class GetMarketBriefHandler:
    def __init__(self, repository: MarketBriefRepository):
        self.repository = repository

    async def handle(self, query: GetMarketBriefQuery) -> MarketBrief:
        brief = await self.repository.get(query.user_id, query.brief_id)
        if brief is None:
            raise MarketBriefNotFoundError(query.brief_id)
        return brief


@dataclass
class GetLatestMarketBriefQuery:
    user_id: int


class GetLatestMarketBriefHandler:
    def __init__(self, repository: MarketBriefRepository):
        self.repository = repository

    async def handle(self, query: GetLatestMarketBriefQuery) -> MarketBrief:
        brief = await self.repository.get_latest(query.user_id)
        if brief is None:
            raise MarketBriefNotFoundError()
        return brief
