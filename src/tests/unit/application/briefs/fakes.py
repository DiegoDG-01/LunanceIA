"""Redactor de briefs falso: devuelve un borrador fijo sin llamar a ningún modelo."""

from application.briefs.generation.draft import (
    BriefDraft,
    DraftAsset,
    DraftImpact,
    DraftMacroFactor,
    DraftNews,
    DraftSource,
    DraftSummaryItem,
)
from application.interfaces.brief_writer import (
    BriefRequest,
    BriefWriterError,
    BriefWriterResult,
    BriefWriterUsage,
)


def news(
    title: str,
    level: str = "importante",
    direction: str = "alza",
    magnitude: str = "alto",
    confirmed: bool = True,
    sources: list[DraftSource] | None = None,
) -> DraftNews:
    return DraftNews(
        level=level,  # type: ignore[arg-type]
        title=title,
        summary=f"Resumen de {title}",
        investor_relevance="alta",
        impact=DraftImpact(
            direction=direction,  # type: ignore[arg-type]
            magnitude=magnitude,  # type: ignore[arg-type]
            mechanism="Mueve el precio",
        ),
        horizon="corto",
        confirmed=confirmed,
        published_date="2026-12-03",
        sources=sources
        if sources is not None
        else [DraftSource(name="Reuters", url="https://www.reuters.com/x")],
    )


def draft_for(request: BriefRequest) -> BriefDraft:
    """Una noticia crítica al alza para el primer activo; el resto, sin noticias."""
    tickers = [a.ticker for a in request.assets]
    first = tickers[0]
    return BriefDraft(
        executive_summary=[
            DraftSummaryItem(level="critica", text="Lo más importante", tickers=[first])
        ],
        assets=[
            DraftAsset(
                ticker=ticker,
                bias="alza" if ticker == first else "neutral",
                headline=f"Titular de {ticker}",
                news=[news(f"Noticia de {ticker}", level="critica")]
                if ticker == first
                else [],
            )
            for ticker in tickers
        ],
        macro_factors=[
            DraftMacroFactor(
                factor="USD/MXN",
                description="El peso se aprecia",
                direction="baja",
                affected_tickers=tickers,
            )
        ],
        upcoming_events=[],
    )


class FakeBriefWriter:
    def __init__(self, *, errors: list[BriefWriterError] | None = None) -> None:
        self.requests: list[BriefRequest] = []
        self._errors = list(errors or [])

    @property
    def model_name(self) -> str:
        return "fake:writer"

    async def write(self, request: BriefRequest) -> BriefWriterResult:
        self.requests.append(request)
        if self._errors:
            raise self._errors.pop(0)
        return BriefWriterResult(
            draft=draft_for(request),
            usage=BriefWriterUsage(input_tokens=1000, output_tokens=200, requests=4),
            model_name=self.model_name,
        )
