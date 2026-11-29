from dataclasses import dataclass
from datetime import date

from domain.entities.briefs.market_brief import MarketBriefSummary
from domain.repositories.briefs.market_brief_repository import MarketBriefRepository


@dataclass
class ListMarketBriefsQuery:
    user_id: int
    from_date: date | None = None
    to_date: date | None = None
    limit: int = 10
    offset: int = 0


class ListMarketBriefsHandler:
    def __init__(self, repository: MarketBriefRepository):
        self.repository = repository

    async def handle(self, query: ListMarketBriefsQuery) -> list[MarketBriefSummary]:
        return await self.repository.list_summaries(
            query.user_id,
            from_date=query.from_date,
            to_date=query.to_date,
            limit=query.limit,
            offset=query.offset,
        )
