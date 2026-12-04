"""Briefs de mercado generados por un bot de IA (n8n).

El bot los sube con `PUT /briefs/{id}/` y una IA los lee por MCP. El contenido se
guarda tal cual: el servidor solo exige `id`, `date`, `generated_at` y `schema_version`.
"""

from datetime import date
from typing import Annotated, Any, cast

from fastapi import APIRouter, Body, Depends, Path, Query, Request, Response, status

from application.briefs.commands.delete_market_brief import (
    DeleteMarketBriefCommand,
    DeleteMarketBriefHandler,
)
from application.briefs.commands.upsert_market_brief import (
    UpsertMarketBriefCommand,
    UpsertMarketBriefHandler,
)
from application.briefs.queries.get_brief_analysis import (
    BriefAnalysisView,
    GetBriefAnalysisHandler,
    GetBriefAnalysisQuery,
)
from application.briefs.queries.get_market_brief import (
    GetLatestMarketBriefHandler,
    GetLatestMarketBriefQuery,
    GetMarketBriefHandler,
    GetMarketBriefQuery,
)
from application.briefs.queries.list_market_briefs import (
    ListMarketBriefsHandler,
    ListMarketBriefsQuery,
)
from domain.entities.users.user import User
from domain.objects.enums import APIKeyScope
from infrastructure.rate_limiting.limiters import (
    enforce_rate_limit,
    limiter_5_per_minute,
    limiter_20_per_minute,
    limiter_50_per_minute,
)
from presentation.dependencies.auth_deps import require_scope
from presentation.dependencies.idempotency_deps import (
    Idempotency,
    accept_idempotency_key,
)
from presentation.dependencies.market_brief_deps import (
    get_brief_analysis_handler,
    get_delete_market_brief_handler,
    get_latest_market_brief_handler,
    get_list_market_briefs_handler,
    get_market_brief_handler,
    get_upsert_market_brief_handler,
)
from presentation.schemas.responses.market_brief import (
    BriefAnalysisResponse,
    MarketBriefResponse,
    MarketBriefSummaryResponse,
    UpsertMarketBriefResponse,
)

router = APIRouter()

# El análisis revela pesos y montos del portafolio: además de leer briefs, pide leer
# inversiones.
ANALYSIS_SCOPES = [Depends(require_scope(APIKeyScope.INVESTMENTS_READ.value))]

BriefId = Annotated[
    str,
    Path(
        min_length=1,
        max_length=100,
        pattern=r"^\.*[A-Za-z0-9_-][A-Za-z0-9._-]*$",
        description="Id del brief, el mismo que trae el campo `id` del JSON",
    ),
]


@router.get("/", response_model=list[MarketBriefSummaryResponse])
async def list_market_briefs(
    request: Request,
    from_date: date | None = Query(None, description="Desde esta fecha (YYYY-MM-DD)"),
    to_date: date | None = Query(None, description="Hasta esta fecha (YYYY-MM-DD)"),
    limit: int = Query(10, ge=1, le=100, description="Máximo de resultados"),
    offset: int = Query(0, ge=0, description="Offset para paginación"),
    current_user: User = Depends(require_scope(APIKeyScope.BRIEFS_READ.value)),
    handler: ListMarketBriefsHandler = Depends(get_list_market_briefs_handler),
):
    """Lista los briefs (más recientes primero) sin su contenido."""
    await enforce_rate_limit(limiter_50_per_minute, request)
    query = ListMarketBriefsQuery(
        user_id=cast(int, current_user.id),
        from_date=from_date,
        to_date=to_date,
        limit=limit,
        offset=offset,
    )
    briefs = await handler.handle(query)
    return [MarketBriefSummaryResponse(**brief.__dict__) for brief in briefs]


# Antes de `/{brief_id}/`: si no, "latest" se leería como un id.
@router.get("/latest/", response_model=MarketBriefResponse)
async def get_latest_market_brief(
    request: Request,
    current_user: User = Depends(require_scope(APIKeyScope.BRIEFS_READ.value)),
    handler: GetLatestMarketBriefHandler = Depends(get_latest_market_brief_handler),
):
    """El brief más reciente, con su contenido completo."""
    await enforce_rate_limit(limiter_50_per_minute, request)
    brief = await handler.handle(
        GetLatestMarketBriefQuery(user_id=cast(int, current_user.id))
    )
    return MarketBriefResponse(**brief.__dict__)


def _analysis_response(view: BriefAnalysisView) -> BriefAnalysisResponse:
    return BriefAnalysisResponse.model_validate(
        {
            "brief_id": view.brief.brief_id,
            "brief_date": view.brief.brief_date,
            "status": view.analysis.status.value,
            "method_version": view.analysis.method_version,
            "computed_at": view.analysis.computed_at,
            "brief_stale": view.brief_stale,
            "result": view.result,
            "error": view.analysis.error,
        }
    )


@router.get(
    "/latest/analysis/",
    response_model=BriefAnalysisResponse,
    dependencies=ANALYSIS_SCOPES,
)
async def get_latest_brief_analysis(
    request: Request,
    current_user: User = Depends(require_scope(APIKeyScope.BRIEFS_READ.value)),
    handler: GetBriefAnalysisHandler = Depends(get_brief_analysis_handler),
):
    """Análisis del brief más reciente: probabilidad de subida/baja por activo y del
    portafolio, cruzando noticias, precios y tenencias. Se calcula sin IA; si aún no
    existe, se calcula en ese momento."""
    await enforce_rate_limit(limiter_20_per_minute, request)
    view = await handler.handle(
        GetBriefAnalysisQuery(user_id=cast(int, current_user.id))
    )
    return _analysis_response(view)


@router.get(
    "/{brief_id}/analysis/",
    response_model=BriefAnalysisResponse,
    dependencies=ANALYSIS_SCOPES,
)
async def get_brief_analysis(
    request: Request,
    brief_id: BriefId,
    current_user: User = Depends(require_scope(APIKeyScope.BRIEFS_READ.value)),
    handler: GetBriefAnalysisHandler = Depends(get_brief_analysis_handler),
):
    """Análisis de un brief por su id."""
    await enforce_rate_limit(limiter_20_per_minute, request)
    view = await handler.handle(
        GetBriefAnalysisQuery(user_id=cast(int, current_user.id), brief_id=brief_id)
    )
    return _analysis_response(view)


@router.get("/{brief_id}/", response_model=MarketBriefResponse)
async def get_market_brief(
    request: Request,
    brief_id: BriefId,
    current_user: User = Depends(require_scope(APIKeyScope.BRIEFS_READ.value)),
    handler: GetMarketBriefHandler = Depends(get_market_brief_handler),
):
    """Un brief por su id, con su contenido completo."""
    await enforce_rate_limit(limiter_50_per_minute, request)
    brief = await handler.handle(
        GetMarketBriefQuery(user_id=cast(int, current_user.id), brief_id=brief_id)
    )
    return MarketBriefResponse(**brief.__dict__)


@router.put("/{brief_id}/", response_model=UpsertMarketBriefResponse)
async def upsert_market_brief(
    request: Request,
    brief_id: BriefId,
    payload: Annotated[
        dict[str, Any],
        Body(
            description=(
                "El JSON del brief tal cual lo genera el bot. Obligatorios: `id` (igual "
                "al de la URL), `date` (YYYY-MM-DD), `generated_at` (ISO 8601) y "
                "`schema_version`. El resto se guarda sin cambios."
            ),
        ),
    ],
    current_user: User = Depends(require_scope(APIKeyScope.BRIEFS_WRITE.value)),
    handler: UpsertMarketBriefHandler = Depends(get_upsert_market_brief_handler),
    idempotency: Idempotency = Depends(accept_idempotency_key),
):
    """Sube un brief. Si ya existe uno con ese id lo reemplaza (`created: false`),
    así que repetir la subida es seguro."""
    await enforce_rate_limit(limiter_20_per_minute, request)
    command = UpsertMarketBriefCommand(
        user_id=cast(int, current_user.id), brief_id=brief_id, payload=payload
    )

    async def operation():
        result = await handler.handle(command)
        return UpsertMarketBriefResponse(
            **result.brief.__dict__, created=result.created
        )

    return await idempotency.run(cast(int, current_user.id), operation)


@router.delete("/{brief_id}/", status_code=status.HTTP_204_NO_CONTENT)
async def delete_market_brief(
    request: Request,
    brief_id: BriefId,
    current_user: User = Depends(require_scope(APIKeyScope.BRIEFS_WRITE.value)),
    handler: DeleteMarketBriefHandler = Depends(get_delete_market_brief_handler),
    idempotency: Idempotency = Depends(accept_idempotency_key),
):
    """Elimina un brief de forma permanente."""
    await enforce_rate_limit(limiter_5_per_minute, request)
    command = DeleteMarketBriefCommand(
        user_id=cast(int, current_user.id), brief_id=brief_id
    )

    async def operation():
        await handler.handle(command)
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    return await idempotency.run(cast(int, current_user.id), operation)
