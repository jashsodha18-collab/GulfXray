"""Validation rules for files, funds and allocations."""

from __future__ import annotations

import math
import re
from datetime import date, datetime

import pandas as pd

import config
from core.models import Bucket, Classification, Fund, Issue, Severity
from core.normalisation import clean_text, is_sample_id, is_valid_isin

HOLDINGS_REQUIRED = [
    "fund_name", "ticker", "fund_isin", "holdings_as_of_date",
    "security_name", "security_isin", "weight_pct",
]
HOLDINGS_OPTIONAL = [
    "security_ticker", "exchange", "country", "sector", "asset_class",
    "currency", "market_value", "quantity",
]
# Fund-level metadata a file may also carry; the interface can supply it instead.
HOLDINGS_METADATA = [
    "classification", "data_source", "listing_exchange", "fund_domicile", "investment_geography",
]
DIRECT_REQUIRED = ["security_name", "ticker", "isin", "exchange", "allocation_pct"]
DIRECT_OPTIONAL = ["sector", "asset_class", "currency", "market_value", "country"]


def error(code: str, message: str, subject: str = "") -> Issue:
    return Issue(Severity.ERROR, code, message, subject)


def warning(code: str, message: str, subject: str = "") -> Issue:
    return Issue(Severity.WARNING, code, message, subject)


def info(code: str, message: str, subject: str = "") -> Issue:
    return Issue(Severity.INFO, code, message, subject)


def check_columns(df: pd.DataFrame, required: list[str], known: list[str]) -> list[Issue]:
    issues = []
    blank = [i for i, c in enumerate(df.columns) if not c]
    if blank:
        issues.append(error("blank_column", "A column with data has no heading"))
    duplicated = sorted(set(df.columns[df.columns.duplicated()]) - {""})
    if duplicated:
        issues.append(error("duplicate_column", f"Repeated columns: {', '.join(duplicated)}"))
    missing = [c for c in required if c not in df.columns]
    if missing:
        issues.append(error("missing_column", f"Missing required columns: {', '.join(missing)}"))
    unknown = [c for c in df.columns if c and c not in known]
    if unknown:
        issues.append(info("unknown_column", f"Ignored columns: {', '.join(unknown)}"))
    if df.empty:
        issues.append(error("empty_file", "The file has no data rows"))
    return issues


def parse_number(value: object) -> float | None:
    """Parse '12.5', '12.5%' or '1,234.5'. Returns None when it is not a number."""
    text = clean_text(value).rstrip("%").strip()
    if "_" in text:  # Python reads 1_2 as 12
        return None
    # A leading zero means a decimal comma ("0,050"), which is refused, not read as 50.
    if re.fullmatch(r"[+-]?[1-9]\d{0,2}(,\d{3})+(\.\d+)?", text):
        text = text.replace(",", "")
    try:
        number = float(text)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def parse_date(value: object) -> date | None:
    """Accept ISO dates or a spelled-out month. 03/04/2026 is ambiguous and refused."""
    text = clean_text(value)
    for fmt in ("%Y-%m-%d", "%d %b %Y", "%d-%b-%Y", "%b %d, %Y", "%d %B %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def check_fund(fund: Fund, today: date | None = None) -> list[Issue]:
    """Checks on a parsed fund. An error means the fund must not be used."""
    today = today or date.today()
    who = fund.name
    issues: list[Issue] = []
    if is_sample_id(fund.isin) and not fund.synthetic:
        issues.append(error(
            "sample_identifier", "Sample codes are only allowed in synthetic files", who))
    elif not is_valid_isin(fund.isin) and not is_sample_id(fund.isin):
        issues.append(error("invalid_fund_isin", f"Fund ISIN '{fund.isin}' fails validation", who))
    if fund.as_of and fund.as_of > today:
        issues.append(error("future_date", f"Disclosure date {fund.as_of} is in the future", who))
    if not fund.has_holdings:
        return issues

    h, coverage = fund.holdings, round(fund.coverage, 10)  # 101% must not fail on float noise
    if coverage > config.MAX_DISCLOSED_WEIGHT:
        issues.append(error("weights_exceed_100", f"Weights total {coverage:.2%}", who))
    elif coverage > 1 + 1e-9:
        issues.append(warning(
            "rounding_excess", f"Weights total {coverage:.2%}; excess is shown, not rescaled", who))
    elif coverage <= 0:
        issues.append(error("weights_not_positive", f"Weights total {coverage:.2%}", who))
    elif len(h) >= 3 and 0.009 <= coverage <= 0.0101:
        issues.append(error(
            "decimal_weights", "Weights total about 1. weight_pct must be in percent "
            "(12.5 for 12.5%), not decimals", who))
    elif coverage <= 0.0101:
        issues.append(warning(
            "small_total", f"Weights total only {coverage:.2%}. Check that weight_pct is in percent "
            "(12.5 for 12.5%), not decimals", who))
    if coverage < config.COMPLETE_COVERAGE and fund.classification in (
        Classification.FULL, Classification.MANUAL, Classification.SYNTHETIC
    ):
        issues.append(warning(
            "incomplete_holdings", f"Classified '{fund.classification.value}' but only "
            f"{coverage:.2%} is disclosed; treated as incomplete", who))
    securities = int((h["bucket"] == Bucket.SECURITY).sum())
    if fund.classification is Classification.TOP_TEN and securities > 10:
        issues.append(warning(
            "top_ten_count", f"Classified as top-ten but lists {securities} securities", who))
    if not fund.synthetic and fund.as_of and (today - fund.as_of).days > config.STALE_AFTER_DAYS:
        issues.append(warning(
            "stale_disclosure", f"Disclosure is {(today - fund.as_of).days} days old", who))
    return issues


def check_date_consistency(funds: list[Fund]) -> list[Issue]:
    """Flag funds whose holdings were struck on different dates."""
    dated = [f for f in funds if f.as_of and f.has_holdings]
    if len({f.as_of for f in dated}) < 2:
        return []
    oldest, newest = min(dated, key=lambda f: f.as_of), max(dated, key=lambda f: f.as_of)
    gap = (newest.as_of - oldest.as_of).days
    make = warning if gap > config.DATE_GAP_WARNING_DAYS else info
    return [make(
        "inconsistent_dates",
        f"Disclosure dates span {gap} days: {oldest.name} ({oldest.as_of}) to "
        f"{newest.name} ({newest.as_of}). Weights may not be comparable")]


def check_allocations(
    allocations: dict[str, float],
    min_instruments: int = config.MIN_INSTRUMENTS,
    max_instruments: int = config.MAX_INSTRUMENTS,
) -> list[Issue]:
    """Validate decimal allocations: finite, non-negative, 2-20 instruments, total 100%."""
    issues = []
    for key, value in allocations.items():
        if not math.isfinite(value):
            issues.append(error("invalid_allocation", "Allocation is not a number", key))
        elif value < 0:
            issues.append(error("negative_allocation", "Allocation is negative", key))
    if issues:
        return issues
    active = [v for v in allocations.values() if v > 0]
    if not min_instruments <= len(active) <= max_instruments:
        issues.append(error(
            "instrument_count", f"A portfolio needs {min_instruments} to {max_instruments} "
            f"instruments; this one has {len(active)}"))
    total = math.fsum(active)
    if abs(total - 1) > config.ALLOCATION_TOLERANCE:
        issues.append(error("allocation_total", f"Allocations total {total:.2%}, not 100%"))
    return issues
