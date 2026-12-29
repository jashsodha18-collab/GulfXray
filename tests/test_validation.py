import io
from datetime import date

import pandas as pd
import pytest

from core.data_loader import parse_direct, parse_holdings, read_csv, to_safe_csv
from core.models import Bucket, Classification, has_errors
from core.validation import check_allocations, parse_date, parse_number
from tests.conftest import HOMES, BANK, FUND_A

HEADER = "fund_name,ticker,fund_isin,holdings_as_of_date,security_name,security_isin,weight_pct"
DIRECT_HEADER = "security_name,ticker,isin,exchange,allocation_pct"


def holdings(*rows, header=HEADER, kind=Classification.FULL, fund_isin=FUND_A, day="2026-11-30"):
    lines = [f"Test Fund,TST,{fund_isin},{day},{r}" for r in rows]
    return parse_holdings("\n".join([header, *lines]).encode(), kind, "test")


def codes(result):
    return {i.code for i in result.issues}


def test_valid_file():
    r = holdings(f"Homes,{HOMES},60", f"BANK,{BANK},40%")
    assert not has_errors(r.issues)
    assert r.funds[0].coverage == pytest.approx(1)
    assert r.funds[0].is_complete


def test_missing_columns_and_empty_files():
    assert "missing_column" in codes(parse_holdings(b"fund_name,ticker\na,b", Classification.FULL))
    assert "empty_file" in codes(parse_holdings(HEADER.encode(), Classification.FULL))
    assert codes(parse_holdings(b"", Classification.FULL)) == {"unreadable_csv"}
    assert codes(parse_holdings(b"\xff\xfe\x00", Classification.FULL)) == {"bad_encoding"}


def test_repeated_column_is_rejected():
    r = parse_holdings(f"{HEADER},weight_pct\na,b,c,d,e,f,1,2".encode(), Classification.FULL)
    assert "duplicate_column" in codes(r)


def test_classification_is_never_assumed():
    r = holdings(f"Homes,{HOMES},100", kind=None)
    assert "unclassified" in codes(r)
    assert r.funds == []


def test_top_ten_is_never_complete():
    r = holdings(f"Homes,{HOMES},60", f"BANK,{BANK},40", kind=Classification.TOP_TEN)
    assert r.funds[0].coverage == pytest.approx(1)
    assert not r.funds[0].is_complete


def test_full_file_with_low_coverage_is_incomplete():
    r = holdings(f"Homes,{HOMES},60")
    assert "incomplete_holdings" in codes(r)
    assert r.funds[0].coverage == pytest.approx(0.6)
    assert r.funds[0].status == "Incomplete"


@pytest.mark.parametrize("rows,code", [
    ((f"Homes,{HOMES},70", f"BANK,{BANK},40"), "weights_exceed_100"),
    ((f"Homes,{HOMES},abc",), "invalid_weight"),
    ((f"Homes,{HOMES},-5", f"BANK,{BANK},100"), "negative_weight"),
    ((f"Homes,{HOMES},0.5", f"BANK,{BANK},0.3", "Other,,0.2"), "decimal_weights"),
    ((f"Homes,{HOMES},50", f"Homes,{HOMES},50"), "duplicate_row"),
])
def test_bad_rows_reject_the_fund(rows, code):
    r = holdings(*rows)
    assert code in codes(r)
    assert has_errors(r.issues)
    assert r.funds == []


def test_separate_lots_are_summed_with_a_warning():
    r = holdings(f"Homes,{HOMES},60", f"Homes,{HOMES},40")
    assert "duplicate_holding" in codes(r)
    assert not has_errors(r.issues)


def test_bad_fund_isin_and_dates():
    assert "invalid_fund_isin" in codes(holdings(f"A,{HOMES},100", fund_isin="ZZTESTF00019"))
    assert "invalid_date" in codes(holdings(f"A,{HOMES},100", day="03/04/2026"))
    assert "future_date" in codes(holdings(f"A,{HOMES},100", day="2999-01-01"))


def test_asset_classes_go_to_the_right_bucket():
    r = holdings(f"Homes,{HOMES},97,Equity", "USD CASH,,2,", "Index future,,-1,Futures",
                 "Mystery,,1,Widget", header=HEADER + ",asset_class")
    buckets = dict(zip(r.funds[0].holdings["security_name"], r.funds[0].holdings["bucket"]))
    assert buckets == {"Homes": Bucket.SECURITY, "USD CASH": Bucket.CASH,
                       "Index future": Bucket.DERIVATIVE, "Mystery": Bucket.OTHER}


def test_missing_identifier_is_reported():
    assert "missing_isin" in codes(holdings("Homes,,100"))
    assert "invalid_isin" in codes(holdings("Homes,ZZTESTC00019,100"))


def test_identifiers_are_read_as_text():
    df, _ = read_csv(b"ticker,code\nNA,0012\n")
    assert df.iloc[0].tolist() == ["NA", "0012"]


def test_direct_positions():
    r = parse_direct(f"{DIRECT_HEADER}\nHomes,HOMES,{HOMES},DFM,60\nBANK,BANK,{BANK},ADX,40".encode())
    assert r.allocations == pytest.approx({HOMES: 0.6, BANK: 0.4})
    bad = parse_direct(f"{DIRECT_HEADER}\nHomes,HOMES,{HOMES},DFM,-5".encode())
    assert "invalid_allocation" in codes(bad)
    assert bad.allocations == {}


@pytest.mark.parametrize("allocations,code", [
    ({"a": 0.5, "b": 0.4}, "allocation_total"),
    ({"a": 0.7, "b": 0.4}, "allocation_total"),
    ({"a": 1.2, "b": -0.2}, "negative_allocation"),
    ({"a": float("nan"), "b": 1.0}, "invalid_allocation"),
    ({"a": 1.0}, "instrument_count"),
    ({str(i): 1 / 21 for i in range(21)}, "instrument_count"),
])
def test_invalid_allocations(allocations, code):
    assert code in {i.code for i in check_allocations(allocations)}


def test_valid_allocations():
    assert check_allocations({"a": 0.5, "b": 0.5, "c": 0.0}) == []
    assert check_allocations({str(i): 0.05 for i in range(20)}) == []


def test_number_and_date_parsing():
    assert parse_number("1,234.5") == 1234.5
    assert parse_number("12.5%") == 12.5
    assert parse_number("1,5") is None
    assert parse_number("inf") is None
    assert parse_date("30 Nov 2026") == date(2026, 11, 30)


def test_export_neutralises_formulas():
    out = to_safe_csv(pd.DataFrame({"name": ["=1+1", "@x", "Homes"], "n": [-1.0, 2.0, 3.0]}))
    back = pd.read_csv(io.BytesIO(out))
    assert list(back["name"]) == ["'=1+1", "'@x", "Homes"]
    assert list(back["n"]) == [-1, 2, 3]
