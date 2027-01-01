"""Awkward files and boundaries: nothing may be merged, lost or misread without a message."""

import re
from datetime import date, timedelta
from itertools import permutations
from pathlib import Path

import pytest

import config
from core.concentration import by_dimension, top_n
from core.data_loader import merge_securities, parse_direct, parse_holdings
from core.matching import ManualMapping, build_master
from core.models import Bucket, Classification, Library, Security
from core.normalisation import ASSET_CLASSES, classify_asset
from core.overlap import overlap
from core.portfolio import analyse, compare
from core.validation import check_allocations, check_fund, parse_number
from tests.conftest import BANK, ESTATES, FUND_A, FUND_B, HOMES, fund, holding, library

HEAD = "fund_name,ticker,fund_isin,holdings_as_of_date,security_name,security_isin,weight_pct"
DIRECT = "security_name,ticker,isin,exchange,allocation_pct,sector,asset_class"


def codes(issues):
    return {i.code for i in issues}


def holdings(*rows, kind=Classification.PARTIAL, extra=""):
    lines = [HEAD + extra, *(f"Fund,FND,{FUND_A},2026-11-30,{r}" for r in rows)]
    return parse_holdings("\n".join(lines).encode(), kind, "test")


def direct(*rows):
    return parse_direct("\n".join([DIRECT, *rows]).encode())


def pair(a, b, *securities):
    return build_master(library([fund(FUND_A, a), fund(FUND_B, b)], securities))


def key(master, instrument):
    return master.lines_for(instrument)["key"].iloc[0]


# Matching

@pytest.mark.parametrize("a,b", [
    (holding("Example Co", 1, HOMES, "EXA"), holding("Example Co", 1, "", "EXB")),
    (holding("Example Co", 1, "", "EXA"), holding("Example Co", 1, "", "EXB")),
    (holding("Example Co", 1, "", "", "DFM"), holding("Example Co", 1, "", "", "NYSE")),
    (holding("Example Co", 1, HOMES, "EXA"), holding("Example Co", 1, "", "EXB", "DFM")),
], ids=["isin-ticker", "tickers", "exchanges", "full-ticker"])
def test_same_name_with_conflicting_details_stays_separate(a, b):
    m = pair([a], [b])
    assert key(m, FUND_A) != key(m, FUND_B)
    assert "conflicting_ticker" in codes(m.issues)


def test_same_name_with_compatible_details_still_matches():
    m = pair([holding("Example Co", 1, "", "EXA")], [holding("Example Co", 1)])
    assert key(m, FUND_A) == key(m, FUND_B)


def test_a_bare_name_that_fits_two_listings_is_ambiguous_in_any_order():
    for rows in ([("", "EXA"), ("", "EXB"), ("", "")], [("", ""), ("", "EXA"), ("", "EXB")]):
        m = build_master(library([fund(FUND_A, [holding("Example Co", .3, i, t) for i, t in rows])]))
        lines = m.lines_for(FUND_A)
        assert lines["key"].nunique() == 3
        assert lines.loc[lines["ticker"] == "", "method"].item() == "Ambiguous"


def test_placeholder_isins_do_not_merge_different_companies():
    m = pair([holding("Alpha Bank", 1, "TBC")], [holding("Omega Homes", 1, "TBC")])
    assert key(m, FUND_A) != key(m, FUND_B)


def test_direct_positions_sharing_a_placeholder_isin_stay_separate():
    done = direct("Alpha Bank,ALP,TBC,DFM,60,Banks,", "Omega Homes,,TBC,,40,,")
    assert sorted(done.allocations.values()) == [0.4, 0.6]
    lib = library([])
    merge_securities(lib, done.securities[:1])
    merge_securities(lib, done.securities[1:])  # as if uploaded later, in a second file
    omega = next(s for s in lib.securities.values() if s.name == "Omega Homes")
    assert len(lib.securities) == 2 and (omega.ticker, omega.sector) == ("", "")


@pytest.mark.parametrize("rows", [
    [(HOMES, "ACM", "DFM"), ("", "ACM UH", ""), ("", "ACM", ""), ("", "", "")],
    [("", "ACM", ""), ("", "XYZ", ""), ("", "ACM", "")],
    [(HOMES, "ACM", "DFM"), ("", "XYZ", ""), ("", "", "ADX")],
])
def test_load_order_never_changes_a_match(rows):
    results = set()
    for order in permutations(range(len(rows))):
        lines = build_master(library([fund(FUND_A, [
            holding("Acme", 0.1 + i / 100, *rows[i]) for i in order])])).lines_for(FUND_A)
        results.add(tuple(k for _, k in sorted(zip(lines["weight"], lines["key"]))))
    assert len(results) == 1


def test_a_conflicting_row_does_not_hide_a_clear_match():
    m = pair([holding("Acme", .5, HOMES, "ACM", "DFM"), holding("Acme", .2, "", "ACM UH")],
             [holding("Acme", 1, "", "ACM")])
    assert key(m, FUND_B) == f"ISIN:{HOMES}"


def test_a_mapping_stays_with_its_row_when_a_similar_one_is_loaded():
    funds = [fund(FUND_A, [holding("Acme", 1, "", "XYZ")])]
    mapping = ManualMapping(key(build_master(library(funds)), FUND_A), ESTATES, "Checked")
    m = build_master(library(funds, [Security("Acme", ticker="ACM")]), [mapping])
    assert key(m, FUND_A) == f"ISIN:{ESTATES}"
    assert (m.lines["key"] == f"ISIN:{ESTATES}").sum() == 1


def test_unresolved_securities_never_read_the_same_in_the_mapping_list():
    rows = [holding("Homes", 0.4), holding("Homes", 0.1, "", "XYZ")]
    m = build_master(library([fund(FUND_A, rows), fund(FUND_B, rows)],
                             [Security("Homes", HOMES), Security("Homes", ESTATES)]))
    open_rows = m.lines[~m.lines["key"].str.startswith("ISIN:")].drop_duplicates("key")
    labels = open_rows["security_name"] + open_rows["method"].str.lower()
    assert len(labels) > 1 and labels.is_unique


def test_ambiguous_rows_in_two_funds_do_not_count_as_overlap():
    rows = [holding("Homes", 0.4)]
    lib = library([fund(FUND_A, rows), fund(FUND_B, rows)],
                  [Security("Homes", HOMES), Security("Homes", ESTATES)])
    m = build_master(lib)
    assert key(m, FUND_A).startswith("AMBIGUOUS:") and key(m, FUND_A) != key(m, FUND_B)
    assert overlap(lib.funds[FUND_A], lib.funds[FUND_B], m).value == 0


def test_a_ticker_shared_by_two_isins_is_ambiguous():
    m = pair([holding("One", .5, HOMES, "X", "DFM"), holding("Two", .5, ESTATES, "X", "DFM")],
             [holding("Three", 1, "", "X", "DFM")])
    assert key(m, FUND_B).startswith("AMBIGUOUS:")


def test_asset_class_conflict_is_reported():
    m = pair([holding("Homes", 1, HOMES)], [holding("Homes", 1, HOMES, asset_class="Fixed Income")])
    assert "conflicting_asset_class" in codes(m.issues)


# Files that would otherwise lose or misread weight

@pytest.mark.parametrize("rows,code", [
    (("Homes,,0.30", "Bank,,0.08"), "small_total"),
    (("Homes,,30", "Bank,,8", "Total,,38"), "total_row"),
    (('"Homes,,30', "Bank,,20", 'Estates",,10'), "unclosed_quote"),
    (('Homes,,"0,050"',), "invalid_weight"),
    (("Homes,,1_2",), "invalid_weight"),
])
def test_misleading_rows_are_reported(rows, code):
    assert code in codes(holdings(*rows).issues)


def test_unknown_asset_class_is_reported_with_its_weight():
    done = holdings("Homes,,60,Common Stocks", "Bank,,40,Equity", extra=",asset_class")
    message = next(i.message for i in done.issues if i.code == "unknown_asset_class")
    assert "Common Stocks" in message and "60.00%" in message


def test_empty_trailing_columns_are_ignored_but_unnamed_data_is_not():
    assert holdings("Homes,,30,,", extra=",,").funds
    assert "blank_column" in codes(holdings("Homes,,30,x", extra=",").issues)


def test_a_saved_table_index_is_ignored():
    plain = [HEAD, f"Fund,FND,{FUND_A},2026-11-30,Homes,,30", f"Fund,FND,{FUND_A},2026-11-30,Bank,,20"]
    text = "\n".join([f",{plain[0]}", f"0,{plain[1]}", f"1,{plain[2]}"])
    assert parse_holdings(text.encode(), Classification.PARTIAL, "test").funds
    other = text.replace("\n1,", "\n7,")
    assert "blank_column" in codes(
        parse_holdings(other.encode(), Classification.PARTIAL, "test").issues)


def test_total_rows_in_direct_positions_are_rejected():
    done = direct("Homes,HOM,,DFM,60,,", "Total,,,,60,,")
    assert "total_row" in codes(done.issues) and not done.allocations


def test_thousands_separators_still_parse():
    assert parse_number("1,234.5") == 1234.5 and parse_number("0.05") == 0.05


def test_files_with_inconsistent_fund_details_are_rejected():
    text = "\n".join([HEAD, f"Fund,FND,{FUND_A},2026-11-30,Homes,,30",
                      f"Fund,FND,{FUND_A},2026-10-31,Bank,,20"])
    done = parse_holdings(text.encode(), Classification.PARTIAL, "test")
    assert "inconsistent_fund" in codes(done.issues) and not done.funds


# Thresholds, just inside and just outside

@pytest.mark.parametrize("weights,rejected", [((64.23 / 100, 36.77 / 100), False), ((.87, .1411), True)])
def test_disclosed_weight_may_reach_exactly_101_percent(weights, rejected):
    f = fund(FUND_A, [holding(f"H{i}", w) for i, w in enumerate(weights)])
    assert ("weights_exceed_100" in codes(check_fund(f))) is rejected


@pytest.mark.parametrize("weights,complete", [((64.1 / 100, 34.9 / 100), True), ((.96, .0299), False)])
def test_a_full_file_is_complete_from_exactly_99_percent(weights, complete):
    assert fund(FUND_A, [holding(f"H{i}", w) for i, w in enumerate(weights)]).is_complete is complete


@pytest.mark.parametrize("total,valid", [(1.00009, True), (.99991, True), (1.0002, False), (.9998, False)])
def test_allocation_total_tolerance(total, valid):
    assert (not check_allocations({"a": .5, "b": total - .5})) is valid


def test_stale_and_overlong_disclosures_are_flagged():
    day = date(2026, 6, 1)
    f = fund(FUND_A, [holding(f"H{i}", .05) for i in range(11)], Classification.TOP_TEN, day)
    limit = day + timedelta(days=config.STALE_AFTER_DAYS)
    assert codes(check_fund(f, limit)) == {"top_ten_count"}
    assert codes(check_fund(f, limit + timedelta(days=1))) == {"top_ten_count", "stale_disclosure"}


# Groups and scenarios

def test_scenario_survives_a_sector_named_like_a_bucket():
    from core.models import Bucket
    lib = library([
        fund(FUND_A, [holding("Homes", .75, HOMES, sector="Homes"),
                      holding("Money Fund", .20, ESTATES, sector="Cash", asset_class="Fund"),
                      holding("USD CASH", .05, bucket=Bucket.CASH)]),
        fund(FUND_B, [holding("Bank", 1, BANK, sector="Banks")])])
    m = build_master(lib)
    done = compare(*(analyse({FUND_A: a, FUND_B: 1 - a}, lib, m) for a in (.5, .7)), m)
    table = done.dimensions["Sector"]["original"]
    assert table["Cash (sector)"] == pytest.approx(.10) and table["Cash"] == pytest.approx(.025)


def test_sector_spelling_differs_only_by_case():
    lib = library([fund(FUND_A, [holding("Homes", 1, HOMES, sector="Oil & Gas")]),
                   fund(FUND_B, [holding("Bank", 1, BANK, sector="Oil & gas")])])
    table = by_dimension(analyse({FUND_A: .4, FUND_B: .6}, lib, build_master(lib)).result, "Sector")
    assert list(table["group"]) == ["Oil & gas"] and table["total"].item() == pytest.approx(1)


def test_top_five_counts_five_and_largest_sector_ignores_undisclosed():
    rows = [holding(f"H{i}", w, sector="A" if i < 2 else "B") for i, w in
            enumerate((.10, .09, .08, .07, .06, .05))]
    lib = library([fund(FUND_A, rows, Classification.PARTIAL)], [Security("Bank", BANK, sector="C")])
    m = build_master(lib)
    a = analyse({FUND_A: .99, BANK: .01}, lib, m)
    assert top_n(a.result, 5) == pytest.approx(.40 * .99)
    metrics = compare(a, a, m).metrics["original"]
    assert metrics["Largest sector"] == pytest.approx(.26 * .99)


# Importing direct positions

def test_lots_are_summed_and_different_tickers_are_not():
    lots = direct(f"Homes,HOMES,{HOMES},DFM,60,,", f"Homes,HOMES,{HOMES},DFM,40,,")
    assert lots.allocations == {HOMES: pytest.approx(1)}
    assert len(direct("Alpha,AAA,,,60,,", "Alpha,BBB,,,40,,").allocations) == 2


def test_a_corrected_file_replaces_details_and_keeps_what_it_leaves_blank():
    lib = Library()
    merge_securities(lib, direct(f"Homes,HOMES,{HOMES},DFM,100,Wrong,Cash").securities)
    merge_securities(lib, direct(f"Homes,,{HOMES},,100,Homes & land,Equity").securities)
    got = lib.securities[HOMES]
    assert (got.sector, got.asset_class, got.bucket.name) == ("Homes & land", "Equity", "SECURITY")
    assert (got.ticker, got.exchange) == ("HOMES", "DFM")


def test_readme_asset_class_table_matches_the_engine():
    readme = (Path(__file__).parents[1] / "README.md").read_text(encoding="utf-8")
    buckets = {"Security": Bucket.SECURITY, "Cash": Bucket.CASH,
               "Derivative": Bucket.DERIVATIVE, "Other asset": Bucket.OTHER}
    for title, bucket in buckets.items():
        row = next(line for line in readme.splitlines() if line.startswith(f"| {title} | `"))
        for label in re.findall(r"`([^`]+)`", row):
            assert label.upper() in ASSET_CLASSES, label
            assert classify_asset(label, "Example")[1] is bucket, label


def test_comparison_uses_one_spelling_for_a_group():
    lib = library([fund(FUND_A, [holding("Aa", 1, HOMES, sector="Oil & Gas")]),
                   fund(FUND_B, [holding("Bb", 1, BANK, sector="Oil & gas")])])
    m = build_master(lib)
    sectors = compare(*(analyse({FUND_A: a, FUND_B: 1 - a}, lib, m) for a in (.6, .4)), m
                      ).dimensions["Sector"]
    assert len(sectors) == 1 and sectors["change"].abs().max() < 1e-12
