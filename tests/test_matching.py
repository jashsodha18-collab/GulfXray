from core.matching import ManualMapping, build_master, check_mapping
from core.models import Security
from core.normalisation import is_valid_isin, normalise_name
from tests.conftest import ESTATES, HOMES, BANK, FUND_A, FUND_B, fund, holding, library


def keys(master, instrument):
    return list(master.lines_for(instrument)["key"])


def codes(master):
    return {i.code for i in master.issues}


def test_isin_check_digit():
    assert is_valid_isin("ZZTESTF00018")
    assert not is_valid_isin("ZZTESTF00019")
    assert not is_valid_isin("ZZTESTC0001")


def test_same_name_with_different_isins_is_never_merged():
    m = build_master(library([
        fund(FUND_A, [holding("Homes", 1, HOMES)]), fund(FUND_B, [holding("Homes", 1, ESTATES)])]))
    assert keys(m, FUND_A) != keys(m, FUND_B)


def test_same_ticker_with_different_isins_is_flagged_and_separate():
    m = build_master(library([
        fund(FUND_A, [holding("One", 1, HOMES, "X", "DFM")]),
        fund(FUND_B, [holding("Two", 1, ESTATES, "X", "DFM")])]))
    assert keys(m, FUND_A) != keys(m, FUND_B)
    assert "ticker_multiple_isins" in codes(m)


def test_same_isin_with_different_tickers_merges_and_is_flagged():
    m = build_master(library([
        fund(FUND_A, [holding("Homes", 1, HOMES, "HOMES", "DFM")]),
        fund(FUND_B, [holding("Homes", 1, HOMES, "HOMS", "DFM")])]))
    assert keys(m, FUND_A) == keys(m, FUND_B)
    assert "conflicting_ticker" in codes(m)


def test_missing_isin_matches_on_ticker_and_exchange(homes):
    m = build_master(library(
        [fund(FUND_A, [holding("SAMPLE HOMES PJSC", 1, "", "HOMES", "DFM")])], [homes]))
    assert keys(m, FUND_A) == [f"ISIN:{HOMES}"]


def test_ticker_on_another_exchange_does_not_match():
    m = build_master(library(
        [fund(FUND_A, [holding("Something Else", 1, "", "BANK", "NYSE")])],
        [Security("Sample Bank", BANK, "BANK", "ADX")]))
    assert keys(m, FUND_A) == ["TICKER:BANK|NYSE"]


def test_missing_isin_matches_on_exact_normalised_name(homes):
    m = build_master(library([fund(FUND_A, [holding("Sample Homes P.J.S.C.", 1)])], [homes]))
    assert keys(m, FUND_A) == [f"ISIN:{HOMES}"]


def test_similar_names_are_not_fuzzy_matched(homes):
    m = build_master(library([fund(FUND_A, [holding("Sample Home", 1)])], [homes]))
    assert keys(m, FUND_A) == ["NAME:SAMPLE HOME"]


def test_ambiguous_name_stays_separate():
    m = build_master(library([
        fund(FUND_A, [holding("Homes", 0.5, HOMES), holding("Homes", 0.5, ESTATES)]),
        fund(FUND_B, [holding("Homes", 1)])]))
    assert keys(m, FUND_B)[0].startswith("AMBIGUOUS:")
    assert "ambiguous_match" in codes(m)


def test_same_name_but_conflicting_ticker_stays_separate(homes):
    m = build_master(library(
        [fund(FUND_A, [holding("Sample Homes", 1, "", "HOMESB", "DFM")])], [homes]))
    assert keys(m, FUND_A) == ["TICKER:HOMESB|DFM"]
    assert "conflicting_ticker" in codes(m)


def test_share_class_wording_is_kept():
    assert normalise_name("Example Co Class A Ltd") != normalise_name("Example Co Class B Ltd")
    assert normalise_name("Sample Homes PJSC") == normalise_name("SAMPLE  HOMES")


def test_invalid_isin_is_not_merged_by_name(homes):
    bad = HOMES[:-1] + "9"
    m = build_master(library([fund(FUND_A, [holding("Sample Homes", 1, bad)])], [homes]))
    assert keys(m, FUND_A) == [f"UNVERIFIED:{bad}|SAMPLE HOMES"]


def test_manual_mapping_applies_and_is_recorded(homes):
    lib = library([fund(FUND_A, [holding("Sample Hom", 1)])], [homes])
    mapping = ManualMapping("NAME:SAMPLE HOM", HOMES, "Checked on DFM")
    m = build_master(lib, [mapping])
    assert keys(m, FUND_A) == [f"ISIN:{HOMES}"]
    assert list(m.lines_for(FUND_A)["method"]) == ["Manual mapping"]
    assert mapping.created_at


def test_manual_mapping_rules():
    assert check_mapping(ManualMapping(f"ISIN:{BANK}", HOMES, "x"))
    assert check_mapping(ManualMapping("NAME:X", "BAD", "x"))
    assert check_mapping(ManualMapping("NAME:X", HOMES, " "))
    assert check_mapping(ManualMapping("NAME:X", HOMES, "ok")) is None
