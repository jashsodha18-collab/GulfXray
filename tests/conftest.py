"""Shared builders. All weights here are illustrative test values."""

from datetime import date

import pandas as pd
import pytest

from core.models import HOLDING_COLUMNS, Bucket, Classification, Fund, Library, Security

HOMES, BANK, ESTATES = "ZZTESTC00015", "ZZTESTC00023", "ZZTESTC00031"
FUND_A, FUND_B = "ZZTESTF00018", "ZZTESTF00026"


def holding(name, weight, isin="", ticker="", exchange="", sector="", bucket=Bucket.SECURITY,
            country="", asset_class="Equity"):
    return {"security_name": name, "isin": isin, "ticker": ticker, "exchange": exchange,
            "country": country, "sector": sector, "asset_class": asset_class, "currency": "",
            "weight": weight, "bucket": bucket, "market_value": None, "quantity": None}


def fund(isin, rows, classification=Classification.FULL, as_of=date(2026, 11, 30), name=None,
         **kwargs):
    return Fund(name=name or f"Fund {isin[:2]}", isin=isin, as_of=as_of, source="test",
                classification=classification,
                holdings=pd.DataFrame(rows, columns=HOLDING_COLUMNS), **kwargs)


def library(funds=(), securities=()):
    return Library({f.id: f for f in funds}, {s.id: s for s in securities})


@pytest.fixture
def homes():
    return Security("Sample Homes", HOMES, "HOMES", "DFM", "United Arab Emirates",
                    "Homes & land")


@pytest.fixture
def bank():
    return Security("Sample Bank", BANK, "BANK", "ADX", "United Arab Emirates",
                    "Banks & lending")


@pytest.fixture
def example_fund():
    """A made-up fund: Homes 30%, BANK 8%, the rest undisclosed."""
    return fund(FUND_A, [
        holding("Sample Homes", 0.30, HOMES, "HOMES", "DFM", "Homes & land"),
        holding("Sample Bank", 0.08, BANK, "BANK", "ADX", "Banks & lending"),
    ], Classification.PARTIAL)
