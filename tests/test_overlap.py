from datetime import date

import pytest

from core.matching import build_master
from core.models import Bucket, Classification
from core.overlap import overlap
from core.validation import check_date_consistency
from tests.conftest import ESTATES, HOMES, BANK, FUND_A, FUND_B, fund, holding, library


def pair(a, b):
    return overlap(a, b, build_master(library([a, b])))


def test_weighted_overlap():
    o = pair(
        fund(FUND_A, [holding("Homes", 0.6, HOMES), holding("BANK", 0.4, BANK)]),
        fund(FUND_B, [holding("Homes", 0.25, HOMES), holding("Estates", 0.75, ESTATES)]))
    assert o.value == pytest.approx(0.25)
    assert (o.shared_weight_a, o.shared_weight_b) == pytest.approx((0.6, 0.25))
    assert len(o.shared) == 1
    assert o.label == "Weighted overlap"
    assert o.warnings == []


def test_partial_fund_is_observed_overlap():
    o = pair(
        fund(FUND_A, [holding("Homes", 1, HOMES)]),
        fund(FUND_B, [holding("Homes", 0.3, HOMES)], Classification.TOP_TEN))
    assert o.label == "Observed overlap"
    assert any("discloses 30.0%" in w for w in o.warnings)


def test_cash_is_not_overlap():
    cash = holding("AED CASH", 0.5, bucket=Bucket.CASH)
    o = pair(fund(FUND_A, [cash, holding("Homes", 0.5, HOMES)]),
             fund(FUND_B, [cash, holding("BANK", 0.5, BANK)]))
    assert o.value == 0


def test_inconsistent_dates_are_reported():
    a = fund(FUND_A, [holding("Homes", 1, HOMES)], as_of=date(2026, 11, 30))
    b = fund(FUND_B, [holding("Homes", 1, HOMES)], as_of=date(2026, 9, 30))
    assert pair(a, b).date_gap_days == 61
    assert any("materially" in w for w in pair(a, b).warnings)
    assert [i.code for i in check_date_consistency([a, b])] == ["inconsistent_dates"]
    assert check_date_consistency([a, a]) == []
