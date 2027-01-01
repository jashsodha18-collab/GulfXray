"""Portfolio analysis and scenario comparison."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from core.concentration import (
    SecurityConcentration, by_dimension, security_concentration, top_n,
)
from core.lookthrough import LookThrough, look_through
from core.matching import SecurityMaster
from core.models import Issue, Library, has_errors
from core.validation import check_allocations


class InvalidPortfolio(ValueError):
    def __init__(self, issues: list[Issue]):
        self.issues = issues
        super().__init__("; ".join(i.message for i in issues))


@dataclass(frozen=True)
class Analysis:
    allocations: dict[str, float]
    result: LookThrough
    concentration: SecurityConcentration


def analyse(
    allocations: dict[str, float], library: Library, master: SecurityMaster
) -> Analysis:
    """Validate, look through and measure a portfolio."""
    issues = check_allocations(allocations)
    if has_errors(issues):
        raise InvalidPortfolio(issues)
    active = {k: v for k, v in allocations.items() if v > 0}
    result = look_through(active, library, master)
    return Analysis(active, result, security_concentration(result))


def shift_allocation(
    allocations: dict[str, float], instrument_id: str, new_weight: float
) -> dict[str, float]:
    """Set one position and scale the others pro rata so the total stays 100%."""
    if not 0 <= new_weight <= 1:
        raise ValueError("The new weight must be between 0% and 100%")
    others = {k: v for k, v in allocations.items() if k != instrument_id and v > 0}
    rest = sum(others.values())
    if not others:
        raise ValueError("There is no other position to fund the change")
    shifted = {k: v / rest * (1 - new_weight) for k, v in others.items()}
    return {**shifted, instrument_id: new_weight}


@dataclass(frozen=True)
class Comparison:
    metrics: pd.DataFrame
    securities: pd.DataFrame
    dimensions: dict[str, pd.DataFrame]


def _side_by_side(before: pd.Series, after: pd.Series) -> pd.DataFrame:
    table = pd.concat([before.rename("original"), after.rename("hypothetical")], axis=1)
    table = table.astype(float).fillna(0.0)
    table["change"] = table["hypothetical"] - table["original"]
    return table.sort_values("change", key=abs, ascending=False)


def _same_labels(before: pd.Series, after: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Spell each group one way. Its label follows its largest member, which can differ."""
    label = {g.casefold(): g for g in [*after.index, *before.index]}
    return (before.rename(index=lambda g: label[g.casefold()]),
            after.rename(index=lambda g: label[g.casefold()]))


def compare(original: Analysis, hypothetical: Analysis, master: SecurityMaster) -> Comparison:
    """Differences between two valid portfolios. Descriptive only."""
    def metrics(a: Analysis) -> pd.Series:
        sectors = by_dimension(a.result, "Sector")
        known = sectors[sectors["kind"] == "security"]["total"]
        return pd.Series({
            "Largest security": top_n(a.result, 1), "Top 5": top_n(a.result, 5),
            "Top 10": top_n(a.result, 10),
            "Largest sector": float(known.max()) if len(known) else 0.0,
            "Holdings coverage": a.result.coverage,
            "HHI (known securities)": a.concentration.hhi_low,
            "Effective holdings (upper bound)": a.concentration.effective_high,
        })

    securities = _side_by_side(
        original.result.exposures["total"], hypothetical.result.exposures["total"])
    securities.insert(0, "security_name", master.securities["security_name"].reindex(securities.index))
    dimensions = {
        d: _side_by_side(*_same_labels(*(
            by_dimension(a.result, d).set_index("group")["total"]
            for a in (original, hypothetical))))
        for d in ("Sector", "Exchange")
    }
    table = _side_by_side(metrics(original), metrics(hypothetical))
    return Comparison(table.reindex(metrics(original).index), securities, dimensions)
