from fastapi import Depends

from application.briefs.commands.delete_market_brief import DeleteMarketBriefHandler
from application.briefs.commands.upsert_market_brief import UpsertMarketBriefHandler
from application.briefs.queries.get_market_brief import (
    GetLatestMarketBriefHandler,
    GetMarketBriefHandler,
)
from application.briefs.queries.list_market_briefs import ListMarketBriefsHandler
from domain.repositories.unit_of_work import AbstractUnitOfWork
from infrastructure.database.repositories.sqlalchemy_market_brief_repository import (
    SQLAlchemyMarketBriefRepository,
)
from presentation.dependencies.repositories import (
    get_market_brief_repository,
    get_unit_of_work_repository,
)


def get_upsert_market_brief_handler(
    repo: SQLAlchemyMarketBriefRepository = Depends(get_market_brief_repository),
    uow: AbstractUnitOfWork = Depends(get_unit_of_work_repository),
) -> UpsertMarketBriefHandler:
    return UpsertMarketBriefHandler(repo, uow)


def get_delete_market_brief_handler(
    repo: SQLAlchemyMarketBriefRepository = Depends(get_market_brief_repository),
    uow: AbstractUnitOfWork = Depends(get_unit_of_work_repository),
) -> DeleteMarketBriefHandler:
    return DeleteMarketBriefHandler(repo, uow)


def get_market_brief_handler(
    repo: SQLAlchemyMarketBriefRepository = Depends(get_market_brief_repository),
) -> GetMarketBriefHandler:
    return GetMarketBriefHandler(repo)


def get_latest_market_brief_handler(
    repo: SQLAlchemyMarketBriefRepository = Depends(get_market_brief_repository),
) -> GetLatestMarketBriefHandler:
    return GetLatestMarketBriefHandler(repo)


def get_list_market_briefs_handler(
    repo: SQLAlchemyMarketBriefRepository = Depends(get_market_brief_repository),
) -> ListMarketBriefsHandler:
    return ListMarketBriefsHandler(repo)
