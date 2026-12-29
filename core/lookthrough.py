"""Look-through engine: E(j) = sum_i[A(i) * W(i,j)] + D(j).

All weights are decimals. Undisclosed weight is carried as its own line, so
the result always reconciles to 100% without rescaling anything.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from core.matching import SecurityMaster
from core.models import Bucket, Classification, Library

OFFICIAL = {Classification.FULL, Classification.PARTIAL, Classification.TOP_TEN}
CONTRIBUTION_COLUMNS = [
    "instrument", "instrument_name", "key", "bucket", "is_direct", "allocation",
    "weight", "exposure", "method", "verified",
]


class ReconciliationError(RuntimeError):
    """An instrument's parts do not add up to the whole. Never shown as a result."""


@dataclass(frozen=True)
class LookThrough:
    """`contributions` is one row per instrument and line; `exposures` one per security."""

    contributions: pd.DataFrame
    exposures: pd.DataFrame

    def bucket(self, bucket: Bucket) -> float:
        rows = self.contributions["bucket"] == bucket
        return float(self.contributions.loc[rows, "exposure"].sum())

    @property
    def undisclosed(self) -> float:
        return self.bucket(Bucket.UNDISCLOSED)

    @property
    def coverage(self) -> float:
        """Share of the portfolio whose contents are known."""
        return 1 - self.undisclosed

    @property
    def verified(self) -> float:
        """Share resolved to a valid ISIN, held directly or in an official disclosure."""
        c = self.contributions
        return float(c.loc[c["verified"].astype(bool), "exposure"].sum())

    @property
    def direct(self) -> float:
        return float(self.exposures["direct"].sum())

    @property
    def indirect(self) -> float:
        return float(self.exposures["indirect"].sum())


def look_through(
    allocations: dict[str, float], library: Library, master: SecurityMaster
) -> LookThrough:
    """Resolve decimal `allocations` (instrument id -> share) to underlying exposure."""
    frames = []
    for instrument_id, allocation in allocations.items():
        if allocation <= 0:
            continue
        instrument = library.get(instrument_id)
        lines = master.lines_for(instrument_id)
        part = pd.DataFrame({
            "key": lines["key"], "bucket": lines["bucket"], "is_direct": lines["is_direct"],
            "weight": lines["weight"].astype(float), "method": lines["method"],
        })
        if instrument_id in library.funds:
            official = instrument.classification in OFFICIAL and not instrument.synthetic
            part["verified"] = official & part["key"].str.startswith("ISIN:")
            residual = 1 - instrument.coverage
            if abs(residual) > 1e-9:
                bucket = Bucket.UNDISCLOSED if residual > 0 else Bucket.ROUNDING
                part = pd.concat([part, pd.DataFrame([{
                    "key": f"{bucket.value.upper()}:{instrument_id}", "bucket": bucket,
                    "is_direct": False, "weight": residual, "method": "Residual",
                    "verified": False,
                }])], ignore_index=True)
        else:
            part["verified"] = part["key"].str.startswith("ISIN:") & (not instrument.synthetic)
        if abs(part["weight"].sum() - 1) > 1e-6:
            raise ReconciliationError(
                f"{instrument.name} accounts for {part['weight'].sum():.4%} of itself, not 100%")
        part["instrument"], part["instrument_name"] = instrument_id, instrument.name
        part["allocation"] = allocation
        part["exposure"] = allocation * part["weight"]
        frames.append(part[CONTRIBUTION_COLUMNS])
    contributions = (
        pd.concat(frames, ignore_index=True) if frames
        else pd.DataFrame(columns=CONTRIBUTION_COLUMNS))
    return LookThrough(contributions, _aggregate(contributions, master))


def _aggregate(contributions: pd.DataFrame, master: SecurityMaster) -> pd.DataFrame:
    """Combine direct and indirect exposure per security, largest first."""
    c = contributions[contributions["bucket"] == Bucket.SECURITY]
    exposure, direct = c["exposure"].astype(float), c["is_direct"].astype(bool)
    totals = pd.DataFrame({
        "direct": exposure.where(direct, 0.0).groupby(c["key"]).sum(),
        "indirect": exposure.where(~direct, 0.0).groupby(c["key"]).sum(),
        "sources": c.groupby("key")["instrument"].nunique(),
    })
    totals["total"] = totals["direct"] + totals["indirect"]
    columns = ["security_name", "isin", "ticker", "exchange", "country", "sector", "asset_class"]
    result = master.securities[columns].join(totals, how="inner")
    return result.sort_values(["total", "security_name"], ascending=[False, True])
