"""Empata los activos del brief con los instrumentos de Lunance.

Contra las tenencias, en orden (gana la primera regla con un resultado único):
1. `instrument_uuid` igual (schema 1.2).
2. `symbol` igual al símbolo del instrumento (schema 1.2).
3. `ticker` igual al símbolo.
4. El símbolo empieza con el `ticker` (`NAFTRAC` → `NAFTRACISHRS`, `ASUR` → `ASURB`).

Si una regla da varios candidatos, el activo es ambiguo y no se empata: adivinar podría
cruzar las noticias de una emisora con el precio de otra.

Un activo que no está en las tenencias solo se empata con el catálogo por uuid o símbolo
exacto (con o sin el `*` del SIC); el prefijo ahí daría demasiados falsos positivos.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from application.briefs.analysis.reader import BriefAsset
from domain.entities.securities.instrument import Instrument


@dataclass(slots=True)
class MatchResult:
    # Por id de instrumento, los activos del brief que le corresponden.
    matched: dict[int, list[BriefAsset]] = field(default_factory=dict)
    unmatched: list[BriefAsset] = field(default_factory=list)
    # El activo y los símbolos candidatos.
    ambiguous: list[tuple[BriefAsset, list[str]]] = field(default_factory=list)


def _symbol(value: str | None) -> str | None:
    return value.strip().upper() if value else None


def _rules(asset: BriefAsset) -> list[Callable[[Instrument], bool]]:
    uuid = asset.instrument_uuid
    symbol = _symbol(asset.symbol)
    ticker = asset.ticker
    rules: list[Callable[[Instrument], bool]] = []
    if uuid:
        rules.append(lambda i: i.uuid == uuid)
    if symbol:
        rules.append(lambda i: i.symbol.upper() == symbol)
    rules.append(lambda i: i.symbol.upper() == ticker)
    rules.append(lambda i: i.symbol.upper().startswith(ticker))
    return rules


def match_assets(
    assets: Iterable[BriefAsset], instruments: Iterable[Instrument]
) -> MatchResult:
    pool = list(instruments)
    result = MatchResult()
    for asset in assets:
        found: Instrument | None = None
        candidates: list[Instrument] = []
        for rule in _rules(asset):
            candidates = [i for i in pool if rule(i)]
            if len(candidates) == 1:
                found = candidates[0]
                break
            if len(candidates) > 1:
                break
        if found is not None and found.id is not None:
            result.matched.setdefault(found.id, []).append(asset)
        elif len(candidates) > 1:
            result.ambiguous.append(
                (asset, sorted(f"{i.symbol} ({i.market.value})" for i in candidates))
            )
        else:
            result.unmatched.append(asset)
    return result


def catalog_symbols(asset: BriefAsset) -> list[str]:
    """Símbolos exactos a buscar en el catálogo para un activo que no tienes."""
    symbols = [s for s in (_symbol(asset.symbol), asset.ticker) if s]
    with_star = [f"{s}*" for s in symbols if not s.endswith("*")]
    return list(dict.fromkeys(symbols + with_star))


def pick_catalog_match(
    asset: BriefAsset, candidates: Iterable[Instrument]
) -> tuple[Instrument | None, list[Instrument]]:
    """El instrumento del catálogo que corresponde, o None y los candidatos si hay varios.
    Entre varios, prefiere el único al que ya se le siguen precios."""
    wanted = set(catalog_symbols(asset))
    exact = [
        i
        for i in candidates
        if i.uuid == asset.instrument_uuid or i.symbol.upper() in wanted
    ]
    exact = list({i.id: i for i in exact}.values())
    if len(exact) == 1:
        return exact[0], exact
    tracked = [i for i in exact if i.tracked_since is not None]
    if len(tracked) == 1:
        return tracked[0], exact
    return None, exact
