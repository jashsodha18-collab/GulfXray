"""Concentration metrics. All inputs and outputs are decimals (0.25 = 25%)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

import config
from core.lookthrough import LookThrough
from core.models import Bucket, Library
from core.normalisation import exchange_group

DIMENSIONS = {
    "Sector": "sector", "Exchange": "exchange_group", "Country": "country",
    "Asset class": "asset_class",
}


def hhi(weights: pd.Series) -> float:
    """Herfindahl-Hirschman Index: the sum of squared decimal weights (0 to 1)."""
    return float(np.square(weights.astype(float)).sum())


def effective_holdings(index: float) -> float:
    """Number of equally weighted holdings that would give the same HHI."""
    return 1 / index if index > 0 else 0.0


@dataclass(frozen=True)
class SecurityConcentration:
    """HHI with the range that undisclosed holdings leave open.

    The low end assumes the undisclosed part is spread infinitely thin; the
    high end assumes all of it sits in the largest known security. With full
    disclosure both ends are equal.
    """

    hhi_low: float
    hhi_high: float

    @property
    def effective_high(self) -> float:
        return effective_holdings(self.hhi_low)

    @property
    def effective_low(self) -> float:
        return effective_holdings(self.hhi_high)

    @property
    def is_exact(self) -> bool:
        return abs(self.hhi_high - self.hhi_low) < 1e-9


def security_concentration(result: LookThrough) -> SecurityConcentration:
    """HHI on weights of the whole portfolio. Cash and derivatives are not securities."""
    weights = result.exposures["total"]
    low = hhi(weights)
    largest = float(weights.max()) if len(weights) else 0.0
    unknown = max(result.undisclosed, 0.0)
    return SecurityConcentration(low, low - largest**2 + (largest + unknown) ** 2)


def top_n(result: LookThrough, n: int) -> float:
    """Combined exposure of the n largest known securities."""
    return float(result.exposures["total"].head(n).sum())


def by_dimension(result: LookThrough, dimension: str) -> pd.DataFrame:
    """Exposure by group, with non-security buckets listed so it totals 100%."""
    column = DIMENSIONS[dimension]
    e = result.exposures
    if column == "exchange_group":
        groups = e["exchange"].map(exchange_group)
    else:
        groups = e[column].replace("", config.NOT_DISCLOSED)
    # "OIL & GAS" and "Oil & gas" are one group, shown as its largest member spells it. A label
    # that is also a bucket, such as a "Cash" sector, is marked so the two stay apart.
    folded = groups.str.casefold()
    groups = folded.map(groups.groupby(folded).first())
    buckets = {b.value for b in Bucket}
    groups = groups.map(lambda g: f"{g} ({dimension.lower()})" if g in buckets else g)
    known = e.groupby(groups)[["direct", "indirect", "total"]].sum()
    known.index.name = "group"
    known = known.reset_index().assign(kind="security")
    known = known.sort_values("total", ascending=False)
    other = [
        {"group": b.value, "direct": 0.0, "indirect": value, "total": value, "kind": "other"}
        for b in Bucket if b is not Bucket.SECURITY
        and abs(value := result.bucket(b)) > 1e-12
    ]
    if other:
        known = pd.concat([known, pd.DataFrame(other)], ignore_index=True)
    return known.reset_index(drop=True)


def by_instrument_listing(allocations: dict[str, float], library: Library) -> pd.DataFrame:
    """Where the instruments themselves trade, before any look-through."""
    rows = [
        {"group": exchange_group(library.get(i).listing_exchange), "total": a}
        for i, a in allocations.items() if a > 0
    ]
    return (
        pd.DataFrame(rows, columns=["group", "total"]).groupby("group", as_index=False)["total"]
        .sum().sort_values("total", ascending=False, ignore_index=True))


def composition(result: LookThrough) -> dict[str, float]:
    return {b.value: result.bucket(b) for b in Bucket if abs(result.bucket(b)) > 1e-12}
