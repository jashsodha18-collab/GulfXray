"""Domain types shared by the calculation engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import Enum

import pandas as pd

import config


class Classification(str, Enum):
    """How a holdings file was obtained. Every file must carry exactly one."""

    FULL = "Full holdings"
    PARTIAL = "Partial holdings"
    TOP_TEN = "Top-ten factsheet"
    MANUAL = "Manual holdings"
    SYNTHETIC = "Synthetic demonstration"


class Bucket(str, Enum):
    """What a line of a portfolio is. Totals across buckets always equal 100%."""

    SECURITY = "Disclosed securities"
    CASH = "Cash"
    DERIVATIVE = "Derivatives"
    OTHER = "Other assets"
    UNDISCLOSED = "Undisclosed"
    ROUNDING = "Rounding excess"


class Severity(str, Enum):
    ERROR = "Error"
    WARNING = "Warning"
    INFO = "Info"


@dataclass(frozen=True)
class Issue:
    severity: Severity
    code: str
    message: str
    subject: str = ""


def has_errors(issues: list[Issue]) -> bool:
    return any(i.severity is Severity.ERROR for i in issues)


# Canonical holdings columns. Missing text is always "", never NaN.
TEXT_COLUMNS = [
    "security_name",
    "isin",
    "ticker",
    "exchange",
    "country",
    "sector",
    "asset_class",
    "currency",
]
HOLDING_COLUMNS = [*TEXT_COLUMNS, "weight", "bucket", "market_value", "quantity"]


@dataclass(frozen=True)
class Security:
    """A directly held security."""

    name: str
    isin: str = ""
    ticker: str = ""
    exchange: str = ""
    country: str = ""
    sector: str = ""
    asset_class: str = "Equity"
    currency: str = ""
    bucket: Bucket = Bucket.SECURITY
    synthetic: bool = False

    @property
    def id(self) -> str:
        if self.isin:
            from core.normalisation import is_sample_id, is_valid_isin, normalise_name
            if is_valid_isin(self.isin) or is_sample_id(self.isin):
                return self.isin
            # Placeholders such as "TBC" are shared by unrelated companies.
            return f"{self.isin}|{normalise_name(self.name)}"
        if self.ticker and self.exchange:
            return f"{self.ticker}|{self.exchange}"
        return "|".join(p for p in ("NAME", self.name.upper(), self.ticker, self.exchange) if p)

    @property
    def listing_exchange(self) -> str:
        return self.exchange


@dataclass(frozen=True)
class Fund:
    """An ETF. `holdings` may be empty, in which case it is wholly undisclosed.

    Listing exchange, domicile and investment geography are deliberately
    independent: a fund can list in Dubai, be domiciled in Ireland and invest
    across the GCC.
    """

    name: str
    isin: str
    ticker: str = ""
    listing_exchange: str = ""
    domicile: str = ""
    geography: str = ""
    as_of: date | None = None
    classification: Classification | None = None
    source: str = ""
    synthetic: bool = False
    holdings: pd.DataFrame = field(
        default_factory=lambda: pd.DataFrame(columns=HOLDING_COLUMNS), compare=False
    )

    @property
    def id(self) -> str:
        return self.isin

    @property
    def has_holdings(self) -> bool:
        return not self.holdings.empty

    @property
    def coverage(self) -> float:
        """Net disclosed weight (decimal). Never rescaled."""
        return float(self.holdings["weight"].sum()) if self.has_holdings else 0.0

    @property
    def is_complete(self) -> bool:
        """Partial and top-ten files are incomplete whatever their weights sum to."""
        if self.classification in (None, Classification.PARTIAL, Classification.TOP_TEN):
            return False
        return round(self.coverage, 10) >= config.COMPLETE_COVERAGE

    @property
    def status(self) -> str:
        if not self.has_holdings:
            return "No holdings loaded"
        return "Complete" if self.is_complete else "Incomplete"


Instrument = Fund | Security


@dataclass
class Library:
    """Every instrument the user can allocate to, keyed by instrument id."""

    funds: dict[str, Fund] = field(default_factory=dict)
    securities: dict[str, Security] = field(default_factory=dict)

    def get(self, instrument_id: str) -> Instrument:
        if instrument_id in self.funds:
            return self.funds[instrument_id]
        return self.securities[instrument_id]

    def __contains__(self, instrument_id: str) -> bool:
        return instrument_id in self.funds or instrument_id in self.securities
