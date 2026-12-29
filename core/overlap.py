"""Pairwise ETF overlap: sum over shared securities of min(weight A, weight B)."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations

import pandas as pd

import config
from core.matching import SecurityMaster
from core.models import Bucket, Fund


@dataclass(frozen=True)
class Overlap:
    fund_a: Fund
    fund_b: Fund
    shared: pd.DataFrame  # security_name, isin, weight_a, weight_b, contribution

    @property
    def value(self) -> float:
        return float(self.shared["contribution"].sum())

    @property
    def shared_weight_a(self) -> float:
        return float(self.shared["weight_a"].sum())

    @property
    def shared_weight_b(self) -> float:
        return float(self.shared["weight_b"].sum())

    @property
    def is_observed_only(self) -> bool:
        return not (self.fund_a.is_complete and self.fund_b.is_complete)

    @property
    def label(self) -> str:
        return "Observed overlap" if self.is_observed_only else "Weighted overlap"

    @property
    def date_gap_days(self) -> int:
        if not (self.fund_a.as_of and self.fund_b.as_of):
            return 0
        return abs((self.fund_a.as_of - self.fund_b.as_of).days)

    @property
    def warnings(self) -> list[str]:
        notes = [
            f"{f.name} discloses {f.coverage:.1%} of its weight and is treated as incomplete, "
            "so true overlap may be higher."
            for f in (self.fund_a, self.fund_b) if not f.is_complete
        ]
        if self.date_gap_days:
            level = "materially " if self.date_gap_days > config.DATE_GAP_WARNING_DAYS else ""
            notes.append(
                f"Disclosure dates differ {level}by {self.date_gap_days} days "
                f"({self.fund_a.as_of} and {self.fund_b.as_of}).")
        return notes


def _weights(fund: Fund, master: SecurityMaster) -> pd.Series:
    lines = master.lines_for(fund.id)
    lines = lines[lines["bucket"] == Bucket.SECURITY]
    return lines.groupby("key")["weight"].sum()


def overlap(fund_a: Fund, fund_b: Fund, master: SecurityMaster) -> Overlap:
    """Overlap of two funds. Cash and derivatives are never counted as shared."""
    shared = pd.concat(
        [_weights(fund_a, master).rename("weight_a"), _weights(fund_b, master).rename("weight_b")],
        axis=1, join="inner")
    shared["contribution"] = shared[["weight_a", "weight_b"]].min(axis=1)
    shared = master.securities[["security_name", "isin"]].join(shared, how="inner")
    return Overlap(fund_a, fund_b, shared.sort_values("contribution", ascending=False))


def all_overlaps(funds: list[Fund], master: SecurityMaster) -> list[Overlap]:
    loaded = [f for f in funds if f.has_holdings]
    return [overlap(a, b, master) for a, b in combinations(loaded, 2)]
