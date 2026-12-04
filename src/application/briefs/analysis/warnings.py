"""Avisos del análisis: datos faltantes o viejos que bajan la confianza del resultado."""

from dataclasses import dataclass
from enum import StrEnum


class WarningCode(StrEnum):
    NEWS_IGNORED = "NEWS_IGNORED"
    ASSET_IGNORED = "ASSET_IGNORED"
    DUPLICATE_ASSET = "DUPLICATE_ASSET"
    MACRO_IGNORED = "MACRO_IGNORED"
    TICKER_UNMATCHED = "TICKER_UNMATCHED"
    TICKER_AMBIGUOUS = "TICKER_AMBIGUOUS"
    NOT_IN_BRIEF = "NOT_IN_BRIEF"
    NO_PRICES = "NO_PRICES"
    SHORT_HISTORY = "SHORT_HISTORY"
    PRICE_STALE = "PRICE_STALE"
    SPLIT_IN_WINDOW = "SPLIT_IN_WINDOW"
    NO_MXN_VALUE = "NO_MXN_VALUE"
    NO_HOLDINGS = "NO_HOLDINGS"
    NO_PREVIOUS_BRIEFS = "NO_PREVIOUS_BRIEFS"
    BRIEF_STALE = "BRIEF_STALE"


@dataclass(frozen=True, slots=True)
class AnalysisWarning:
    code: WarningCode
    message: str

    def to_dict(self) -> dict[str, str]:
        return {"code": self.code.value, "message": self.message}
