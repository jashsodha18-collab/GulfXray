import pytest

import config
from core.data_loader import (
    load_demo_library, load_demo_portfolios, load_reference, merge_securities, parse_direct,
    parse_holdings,
)
from core.matching import build_master
from core.models import Classification, Security, has_errors
from core.normalisation import is_sample_id, is_valid_isin
from core.portfolio import InvalidPortfolio, analyse, compare, shift_allocation
from tests.conftest import HOMES, BANK, FUND_A, library


@pytest.fixture
def setup(example_fund, homes, bank):
    lib = library([example_fund], [homes, bank])
    return lib, build_master(lib)


def test_invalid_portfolio_is_refused(setup):
    with pytest.raises(InvalidPortfolio):
        analyse({FUND_A: 0.5, HOMES: 0.4}, *setup)


def test_shift_keeps_total_and_proportions():
    shifted = shift_allocation({"a": 0.5, "b": 0.3, "c": 0.2}, "a", 0.75)
    assert sum(shifted.values()) == pytest.approx(1)
    assert shifted["b"] / shifted["c"] == pytest.approx(1.5)
    assert shift_allocation({"a": 0.5, "b": 0.5}, "new", 0.2)["a"] == pytest.approx(0.4)
    with pytest.raises(ValueError):
        shift_allocation({"a": 1.0}, "a", 0.5)


def test_scenario_comparison(setup):
    lib, master = setup
    before = analyse({FUND_A: 0.5, HOMES: 0.25, BANK: 0.25}, lib, master)
    after = analyse({HOMES: 0.5, BANK: 0.5}, lib, master)
    c = compare(before, after, master)
    assert c.securities.at[f"ISIN:{HOMES}", "change"] == pytest.approx(0.5 - 0.40)
    assert c.metrics.at["Holdings coverage", "hypothetical"] == pytest.approx(1)
    assert c.dimensions["Sector"]["change"].sum() == pytest.approx(0)
    assert c.dimensions["Exchange"].at["Undisclosed", "hypothetical"] == 0
    assert before.allocations[FUND_A] == 0.5


def test_direct_position_that_is_an_etf_is_looked_through(example_fund):
    lib = library([example_fund])
    merge_securities(lib, [Security("Some ETF", FUND_A)])
    assert FUND_A not in lib.securities


def test_private_reference_list_is_optional(tmp_path):
    lib = load_reference(tmp_path / "missing.csv")
    assert not lib.funds and not lib.securities


def test_demo_is_wholly_synthetic_and_every_portfolio_reconciles():
    lib = load_demo_library()
    everything = [*lib.funds.values(), *lib.securities.values()]
    assert all(i.synthetic and i.name.startswith("Sample ") for i in everything)
    assert all(is_sample_id(i.isin) and not is_valid_isin(i.isin) for i in everything)
    master = build_master(lib)
    assert set(master.lines["method"]) == {"Sample code", "Ticker + exchange", "Not a security"}
    for allocations in load_demo_portfolios().values():
        result = analyse(allocations, lib, master).result
        assert result.contributions["exposure"].sum() == pytest.approx(1)
        assert result.verified == 0


def test_sample_codes_are_refused_in_files_that_claim_to_be_real():
    data = (config.DATA_DIR / "holdings_template.csv").read_bytes()
    r = parse_holdings(data, Classification.FULL, "a provider")
    assert r.funds == []
    assert "sample_identifier" in {i.code for i in r.issues}


@pytest.mark.parametrize("name", ["demo_direct_positions.csv", "direct_positions_template.csv"])
def test_direct_sample_files_import(name):
    r = parse_direct((config.DATA_DIR / name).read_bytes())
    assert not has_errors(r.issues)
    assert sum(r.allocations.values()) == pytest.approx(1)


def test_holdings_template_imports():
    data = (config.DATA_DIR / "holdings_template.csv").read_bytes()
    r = parse_holdings(data, Classification.SYNTHETIC, "template")
    assert not has_errors(r.issues) and r.funds[0].is_complete
