import pytest

from core.lookthrough import ReconciliationError, look_through
from core.matching import build_master
from core.models import Bucket, Classification
from tests.conftest import HOMES, BANK, FUND_A, FUND_B, fund, holding, library


def run(allocations, lib):
    return look_through(allocations, lib, build_master(lib))


def test_worked_example(example_fund, homes, bank):
    r = run({FUND_A: 0.5, HOMES: 0.25, BANK: 0.25}, library([example_fund], [homes, bank]))
    assert r.exposures.at[f"ISIN:{HOMES}", "total"] == pytest.approx(0.40)
    assert r.exposures.at[f"ISIN:{BANK}", "total"] == pytest.approx(0.29)


def test_direct_and_indirect_are_separated(example_fund, homes, bank):
    r = run({FUND_A: 0.5, HOMES: 0.25, BANK: 0.25}, library([example_fund], [homes, bank]))
    row = r.exposures.loc[f"ISIN:{HOMES}"]
    assert row["direct"] == pytest.approx(0.25)
    assert row["indirect"] == pytest.approx(0.15)
    assert row["sources"] == 2


def test_security_shared_by_two_funds_is_summed():
    a = fund(FUND_A, [holding("Homes", 0.4, HOMES), holding("BANK", 0.6, BANK)])
    b = fund(FUND_B, [holding("Homes", 0.2, HOMES), holding("BANK", 0.8, BANK)])
    r = run({FUND_A: 0.5, FUND_B: 0.5}, library([a, b]))
    assert r.exposures.at[f"ISIN:{HOMES}", "total"] == pytest.approx(0.3)
    assert r.exposures["total"].sum() == pytest.approx(1)


def test_partial_holdings_leave_undisclosed_weight(example_fund, homes):
    r = run({FUND_A: 0.5, HOMES: 0.5}, library([example_fund], [homes]))
    assert r.undisclosed == pytest.approx(0.5 * (1 - 0.38))
    assert r.coverage == pytest.approx(1 - r.undisclosed)
    assert r.contributions["exposure"].sum() == pytest.approx(1)


def test_fund_without_holdings_is_wholly_undisclosed(homes):
    r = run({FUND_A: 0.6, HOMES: 0.4}, library([fund(FUND_A, [])], [homes]))
    assert r.undisclosed == pytest.approx(0.6)


def test_cash_and_derivatives_are_separate_from_securities():
    a = fund(FUND_A, [
        holding("Homes", 0.95, HOMES), holding("AED CASH", 0.04, bucket=Bucket.CASH),
        holding("Future", 0.01, bucket=Bucket.DERIVATIVE)])
    r = run({FUND_A: 1.0}, library([a]))
    assert r.bucket(Bucket.CASH) == pytest.approx(0.04)
    assert r.bucket(Bucket.DERIVATIVE) == pytest.approx(0.01)
    assert len(r.exposures) == 1


def test_rounding_excess_is_shown_not_rescaled():
    a = fund(FUND_A, [holding("Homes", 0.505, HOMES), holding("BANK", 0.5, BANK)])
    r = run({FUND_A: 1.0}, library([a]))
    assert r.exposures["total"].sum() == pytest.approx(1.005)
    assert r.bucket(Bucket.ROUNDING) == pytest.approx(-0.005)
    assert r.undisclosed == 0


def test_verified_excludes_synthetic_and_manual_files(homes):
    rows = [holding("BANK", 1.0, BANK)]
    for classification, synthetic, expected in [
        (Classification.FULL, False, 1.0), (Classification.MANUAL, False, 0.5),
        (Classification.SYNTHETIC, True, 0.5), (Classification.TOP_TEN, True, 0.5),
    ]:
        f = fund(FUND_A, rows, classification, synthetic=synthetic)
        r = run({FUND_A: 0.5, HOMES: 0.5}, library([f], [homes]))
        assert r.verified == pytest.approx(expected)


def test_unaccounted_weight_raises_instead_of_misreporting(homes):
    """A master built before the library changed must fail loudly."""
    lib = library([], [homes])
    stale = build_master(library())
    with pytest.raises(ReconciliationError):
        look_through({HOMES: 1.0}, lib, stale)


def test_result_does_not_depend_on_class_identity(example_fund, homes):
    """Streamlit reloads modules, so stored funds can outlive their class."""
    from types import SimpleNamespace
    lib = library([example_fund], [homes])
    master = build_master(lib)
    lib.funds[FUND_A] = SimpleNamespace(
        name="Reloaded", coverage=example_fund.coverage, classification="Partial holdings",
        synthetic=False)
    assert look_through({FUND_A: 1.0}, lib, master).undisclosed == pytest.approx(1 - 0.38)
