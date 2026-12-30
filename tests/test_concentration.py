import pandas as pd
import pytest

from core.concentration import (
    by_dimension, by_instrument_listing, effective_holdings, hhi, security_concentration, top_n,
)
from core.lookthrough import look_through
from core.matching import build_master
from tests.conftest import ESTATES, HOMES, BANK, FUND_A, fund, holding, library


def run(allocations, lib):
    return look_through(allocations, lib, build_master(lib))


def test_hhi_uses_decimal_weights():
    assert hhi(pd.Series([0.5, 0.5])) == pytest.approx(0.5)
    assert hhi(pd.Series([1.0])) == 1
    assert hhi(pd.Series([0.6, 0.3, 0.1])) == pytest.approx(0.46)


def test_effective_holdings():
    assert effective_holdings(hhi(pd.Series([0.1] * 10))) == pytest.approx(10)
    assert effective_holdings(0) == 0


def test_full_disclosure_gives_an_exact_hhi(homes, bank):
    c = security_concentration(run({HOMES: 0.5, BANK: 0.5}, library([], [homes, bank])))
    assert c.is_exact
    assert c.effective_low == pytest.approx(2)


def test_undisclosed_weight_gives_a_range(homes):
    lib = library([fund(FUND_A, [])], [homes])
    c = security_concentration(run({FUND_A: 0.4, HOMES: 0.6}, lib))
    assert c.hhi_low == pytest.approx(0.36)
    assert c.hhi_high == pytest.approx(1.0)


def test_sector_totals_reconcile(example_fund, homes, bank):
    lib = library([example_fund], [homes, bank])
    table = by_dimension(run({FUND_A: 0.5, HOMES: 0.25, BANK: 0.25}, lib), "Sector")
    totals = table.set_index("group")["total"]
    assert totals["Homes & land"] == pytest.approx(0.40)
    assert totals["Banks & lending"] == pytest.approx(0.29)
    assert totals["Undisclosed"] == pytest.approx(0.31)
    assert totals.sum() == pytest.approx(1)


def test_exchange_uses_the_underlying_listing():
    a = fund(FUND_A, [
        holding("Homes", 0.4, HOMES, "HOMES", "DFM"), holding("BANK", 0.3, BANK, "BANK", "ADX"),
        holding("Saudi Co", 0.2, "", "ZZTEST1", "TADAWUL"), holding("US Co", 0.1, "", "USCO", "NYSE"),
    ], listing_exchange="NASDAQ")
    lib = library([a])
    totals = by_dimension(run({FUND_A: 1.0}, lib), "Exchange").set_index("group")["total"]
    assert totals.to_dict() == pytest.approx(
        {"DFM": 0.4, "ADX": 0.3, "Other GCC": 0.2, "International": 0.1})
    listing = by_instrument_listing({FUND_A: 1.0}, lib)
    assert list(listing["group"]) == ["International"]


def test_missing_sector_is_reported_not_guessed():
    a = fund(FUND_A, [holding("Homes", 0.7, HOMES), holding("Estates", 0.3, ESTATES, sector="Oil & gas")])
    totals = by_dimension(run({FUND_A: 1.0}, library([a])), "Sector").set_index("group")["total"]
    assert totals["Not disclosed"] == pytest.approx(0.7)


def test_top_n(homes, bank):
    r = run({HOMES: 0.7, BANK: 0.3}, library([], [homes, bank]))
    assert top_n(r, 1) == pytest.approx(0.7)
    assert top_n(r, 20) == pytest.approx(1)
