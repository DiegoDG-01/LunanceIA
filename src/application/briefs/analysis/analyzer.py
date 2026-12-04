"""Carga lo que necesita el análisis de un brief, lo calcula y lo guarda.

Un análisis guardado se reutiliza mientras el brief no cambie (mismo hash del contenido) y
el método sea el mismo. Con `refresh=True` se recalcula siempre (precios corregidos,
tenencias nuevas) y solo se escribe si el resultado cambió.
"""

import hashlib
import json
import logging
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import cast

from sqlalchemy.exc import IntegrityError

from application.briefs.analysis.engine import AnalysisInput, Position, analyze
from application.briefs.analysis.matching import (
    MatchResult,
    match_assets,
    pick_catalog_match,
)
from application.briefs.analysis.reader import (
    ParsedBrief,
    UnsupportedBriefSchema,
    is_supported,
    parse_brief,
)
from application.briefs.analysis.scoring import METHOD_VERSION
from application.securities.services.valuation import HoldingValuer
from domain.entities.briefs.brief_analysis import BriefAnalysis
from domain.entities.briefs.market_brief import MarketBrief
from domain.entities.securities.instrument import Instrument
from domain.entities.securities.security_holding import SecurityHolding
from domain.objects.enums import BriefAnalysisStatus, TradeType
from domain.repositories.briefs.brief_analysis_repository import (
    BriefAnalysisRepository,
)
from domain.repositories.briefs.market_brief_repository import MarketBriefRepository
from domain.repositories.securities.instrument_repository import InstrumentRepository
from domain.repositories.securities.price_repository import InstrumentPriceRepository
from domain.repositories.securities.trade_repository import (
    SecurityHoldingRepository,
    SecurityTradeRepository,
)
from domain.repositories.unit_of_work import AbstractUnitOfWork

logger = logging.getLogger(__name__)

# Días naturales de precios hacia atrás: alcanzan para 60 sesiones con feriados de sobra.
PRICE_WINDOW_DAYS = 150
# Briefs anteriores que se leen para encontrar 2 analizables.
PREVIOUS_LOOKBACK = 6
PREVIOUS_ANALYZABLE = 2
# Tras estos fallos seguidos ya no se reintenta solo (sí si el brief cambia).
MAX_ATTEMPTS = 3
CATALOG_SEARCH_LIMIT = 20


def payload_hash(brief: MarketBrief) -> str:
    canonical = json.dumps(
        brief.payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _sum_or_none(values: list[Decimal | None]) -> Decimal | None:
    present = [v for v in values if v is not None]
    return sum(present, Decimal(0)) if present else None


class BriefAnalyzer:
    def __init__(
        self,
        *,
        brief_repository: MarketBriefRepository,
        analysis_repository: BriefAnalysisRepository,
        holding_repository: SecurityHoldingRepository,
        trade_repository: SecurityTradeRepository,
        instrument_repository: InstrumentRepository,
        price_repository: InstrumentPriceRepository,
        valuer: HoldingValuer,
        uow: AbstractUnitOfWork,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._briefs = brief_repository
        self._analyses = analysis_repository
        self._holdings = holding_repository
        self._trades = trade_repository
        self._instruments = instrument_repository
        self._prices = price_repository
        self._valuer = valuer
        self._uow = uow
        self._now = now

    async def ensure(
        self, brief: MarketBrief, *, refresh: bool = False
    ) -> BriefAnalysis:
        """El análisis del brief, calculándolo si falta o ya no corresponde."""
        brief_db_id = cast(int, brief.id)
        current_hash = payload_hash(brief)
        existing = await self._analyses.get_for_brief(brief_db_id)
        # Un fallo que ya agotó sus intentos no se recalcula ni con `refresh`: el job pasa
        # cada 15 minutos y solo llenaría el log con el mismo error.
        if (
            existing is not None
            and self._is_fresh(existing, current_hash)
            and (not refresh or existing.status == BriefAnalysisStatus.FAILED)
        ):
            return existing

        computed = await self._compute(brief, current_hash, existing)
        if existing is not None and self._same_outcome(existing, computed):
            return existing
        try:
            async with self._uow:
                saved = await self._analyses.save(computed)
                await self._uow.commit()
            return saved
        except IntegrityError:
            # Otro proceso (el job o una consulta) lo guardó al mismo tiempo.
            await self._uow.rollback()
            return await self._analyses.get_for_brief(brief_db_id) or computed

    @staticmethod
    def _is_fresh(analysis: BriefAnalysis, current_hash: str) -> bool:
        if (
            analysis.payload_hash != current_hash
            or analysis.method_version != METHOD_VERSION
        ):
            return False
        return (
            analysis.status != BriefAnalysisStatus.FAILED
            or analysis.attempts >= MAX_ATTEMPTS
        )

    @staticmethod
    def _same_outcome(existing: BriefAnalysis, computed: BriefAnalysis) -> bool:
        return (
            existing.status == computed.status
            and existing.status != BriefAnalysisStatus.FAILED
            and existing.payload_hash == computed.payload_hash
            and existing.method_version == computed.method_version
            and existing.result == computed.result
            and existing.error == computed.error
        )

    async def _compute(
        self, brief: MarketBrief, current_hash: str, existing: BriefAnalysis | None
    ) -> BriefAnalysis:
        base = BriefAnalysis(
            id=existing.id if existing else None,
            user_id=brief.user_id,
            market_brief_id=cast(int, brief.id),
            status=BriefAnalysisStatus.DONE,
            method_version=METHOD_VERSION,
            payload_hash=current_hash,
            computed_at=self._now(),
        )
        try:
            parsed = parse_brief(brief.payload)
        except UnsupportedBriefSchema as error:
            return replace(
                base, status=BriefAnalysisStatus.UNSUPPORTED_SCHEMA, error=str(error)
            )
        try:
            output = analyze(await self._load(brief, parsed))
        except Exception:
            logger.exception(
                "Brief analysis failed",
                extra={"user_id": brief.user_id, "brief_id": brief.brief_id},
            )
            previous_attempts = (
                existing.attempts
                if existing is not None
                and existing.status == BriefAnalysisStatus.FAILED
                and existing.payload_hash == current_hash
                else 0
            )
            return replace(
                base,
                status=BriefAnalysisStatus.FAILED,
                error="Error interno al calcular el análisis",
                attempts=previous_attempts + 1,
            )
        return replace(base, result=output.result, prices_as_of=output.prices_as_of)

    async def _load(self, brief: MarketBrief, parsed: ParsedBrief) -> AnalysisInput:
        as_of = brief.brief_date
        previous = await self._previous(brief)

        holdings = await self._holdings.list_for_user(brief.user_id)
        instruments = await self._instruments.get_by_ids(
            list({h.instrument_id for h in holdings})
        )
        positions = await self._positions(holdings, instruments, as_of)

        match = match_assets(parsed.assets, [instruments[i] for i in positions])
        await self._match_catalog(match, instruments)

        closes: dict[int, list[tuple[date, float]]] = {}
        start = as_of - timedelta(days=PRICE_WINDOW_DAYS)
        for instrument_id in instruments:
            prices = await self._prices.get_range(instrument_id, start, as_of)
            closes[instrument_id] = [
                (p.price_date, float(p.close)) for p in prices if p.is_trading_day
            ]

        return AnalysisInput(
            brief_id=brief.brief_id,
            brief_date=as_of,
            # La hora tal cual la escribió el generador (con su zona); la columna está en UTC.
            generated_at=str(
                brief.payload.get("generated_at") or brief.generated_at.isoformat()
            ),
            parsed=parsed,
            previous=previous,
            positions=positions,
            instruments=instruments,
            match=match,
            closes=closes,
            splits=await self._splits(holdings, start, as_of),
        )

    async def _previous(self, brief: MarketBrief) -> list[ParsedBrief]:
        parsed: list[ParsedBrief] = []
        for candidate in await self._briefs.list_before(brief, limit=PREVIOUS_LOOKBACK):
            if not is_supported(candidate.payload):
                continue
            try:
                parsed.append(parse_brief(candidate.payload))
            except UnsupportedBriefSchema:
                continue
            if len(parsed) == PREVIOUS_ANALYZABLE:
                break
        return parsed

    async def _positions(
        self,
        holdings: list[SecurityHolding],
        instruments: dict[int, Instrument],
        as_of: date,
    ) -> dict[int, Position]:
        valuations = await self._valuer.value(holdings, instruments, as_of)
        grouped: dict[int, list[SecurityHolding]] = {}
        for holding in holdings:
            grouped.setdefault(holding.instrument_id, []).append(holding)
        positions: dict[int, Position] = {}
        for instrument_id, group in grouped.items():
            values = [valuations.get(cast(int, h.id), {}) for h in group]
            positions[instrument_id] = Position(
                instrument_id=instrument_id,
                market_value=_sum_or_none([v.get("market_value") for v in values]),
                market_value_mxn=_sum_or_none(
                    [v.get("market_value_mxn") for v in values]
                ),
                cost_basis=sum((h.cost_basis for h in group), Decimal(0)),
            )
        return positions

    async def _match_catalog(
        self, match: MatchResult, instruments: dict[int, Instrument]
    ) -> None:
        """Busca en el catálogo los activos del brief que no tienes."""
        still_unmatched = []
        for asset in match.unmatched:
            candidates = await self._instruments.search(
                asset.ticker, limit=CATALOG_SEARCH_LIMIT
            )
            if asset.symbol and asset.symbol.upper() != asset.ticker:
                candidates += await self._instruments.search(
                    asset.symbol, limit=CATALOG_SEARCH_LIMIT
                )
            if asset.instrument_uuid:
                by_uuid = await self._instruments.get_by_uuid(asset.instrument_uuid)
                if by_uuid is not None:
                    candidates.append(by_uuid)
            found, exact = pick_catalog_match(asset, candidates)
            if found is not None and found.id is not None:
                instruments.setdefault(found.id, found)
                match.matched.setdefault(found.id, []).append(asset)
            elif len(exact) > 1:
                match.ambiguous.append(
                    (asset, sorted(f"{i.symbol} ({i.market.value})" for i in exact))
                )
            else:
                still_unmatched.append(asset)
        match.unmatched = still_unmatched

    async def _splits(
        self, holdings: list[SecurityHolding], start: date, end: date
    ) -> dict[int, list[date]]:
        splits: dict[int, list[date]] = {}
        for holding in holdings:
            trades = await self._trades.list_for_holding(
                holding.account_id, holding.instrument_id
            )
            for trade in trades:
                if (
                    trade.trade_type == TradeType.SPLIT
                    and start < trade.trade_date <= end
                ):
                    splits.setdefault(holding.instrument_id, []).append(
                        trade.trade_date
                    )
        return splits
