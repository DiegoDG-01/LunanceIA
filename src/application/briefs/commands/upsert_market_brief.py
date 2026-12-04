import json
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from domain.entities.briefs.market_brief import MarketBrief
from domain.repositories.briefs.market_brief_repository import MarketBriefRepository
from domain.repositories.unit_of_work import AbstractUnitOfWork
from shared.exceptions.base import ValidationError

# Un brief real pesa ~30 KB; el tope solo corta lo anómalo.
MAX_PAYLOAD_BYTES = 1024 * 1024
# Ids que quedarían tapados por otras rutas (GET /briefs/latest/, /briefs/runs/...).
RESERVED_BRIEF_IDS = {"latest", "runs", "generate", "preferences"}
REQUIRED_FIELDS = ("id", "date", "generated_at", "schema_version")


@dataclass
class UpsertMarketBriefCommand:
    user_id: int
    brief_id: str
    payload: dict[str, Any]


@dataclass(frozen=True)
class UpsertMarketBriefResult:
    brief: MarketBrief
    created: bool


def _invalid(message: str, field: str, code: str, value: Any = None) -> ValidationError:
    """Error 400 que dice qué campo del brief falló (el mensaje solo va al log)."""
    return ValidationError(
        message, [{"loc": ["body", field], "type": code, "input": value}]
    )


def _build_brief(command: UpsertMarketBriefCommand) -> MarketBrief:
    """Valida lo mínimo del JSON y lo envuelve; el contenido se guarda intacto."""
    payload = command.payload
    missing = [name for name in REQUIRED_FIELDS if not payload.get(name)]
    if missing:
        raise ValidationError(
            f"Al brief le faltan campos obligatorios: {', '.join(missing)}",
            [
                {"loc": ["body", name], "type": "BRIEF_FIELD_REQUIRED", "input": None}
                for name in missing
            ],
        )
    if payload["id"] != command.brief_id:
        raise _invalid(
            "El 'id' del cuerpo no coincide con el de la URL",
            "id",
            "BRIEF_ID_MISMATCH",
            payload["id"],
        )
    if command.brief_id in RESERVED_BRIEF_IDS:
        raise _invalid(
            f"'{command.brief_id}' es un id reservado",
            "id",
            "BRIEF_ID_RESERVED",
            command.brief_id,
        )

    try:
        brief_date = date.fromisoformat(str(payload["date"]))
    except ValueError:
        raise _invalid(
            "'date' debe tener formato YYYY-MM-DD",
            "date",
            "BRIEF_DATE_INVALID",
            payload["date"],
        ) from None
    try:
        generated_at = datetime.fromisoformat(str(payload["generated_at"]))
    except ValueError:
        raise _invalid(
            "'generated_at' debe ser una fecha y hora ISO 8601",
            "generated_at",
            "BRIEF_DATETIME_INVALID",
            payload["generated_at"],
        ) from None
    # La BD guarda la hora sin zona: en UTC siempre. La hora original sigue en el payload.
    if generated_at.tzinfo is None:
        generated_at = generated_at.replace(tzinfo=UTC)
    generated_at = generated_at.astimezone(UTC)

    size = len(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
    if size > MAX_PAYLOAD_BYTES:
        raise _invalid(
            f"El brief pesa {size} bytes; el máximo es {MAX_PAYLOAD_BYTES}",
            "payload",
            "BRIEF_TOO_LARGE",
        )

    priority = payload.get("portfolio_max_priority")
    counts = payload.get("counts")
    return MarketBrief(
        user_id=command.user_id,
        brief_id=command.brief_id,
        brief_date=brief_date,
        generated_at=generated_at,
        schema_version=str(payload["schema_version"])[:20],
        portfolio_max_priority=priority[:30] if isinstance(priority, str) else None,
        counts=counts if isinstance(counts, dict) else None,
        payload=payload,
    )


class UpsertMarketBriefHandler:
    def __init__(self, repository: MarketBriefRepository, uow: AbstractUnitOfWork):
        self.repository = repository
        self.uow = uow

    async def handle(
        self, command: UpsertMarketBriefCommand
    ) -> UpsertMarketBriefResult:
        brief = _build_brief(command)
        async with self.uow:
            saved, created = await self.repository.upsert(brief)
            await self.uow.commit()
        return UpsertMarketBriefResult(brief=saved, created=created)
