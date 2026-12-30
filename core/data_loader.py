"""CSV parsing. Turns uploaded bytes into validated domain objects."""

from __future__ import annotations

import io
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

import config
from core import normalisation as norm
from core.models import (
    HOLDING_COLUMNS, Bucket, Classification, Fund, Issue, Library, Security, has_errors,
)
from core.validation import (
    DIRECT_OPTIONAL, DIRECT_REQUIRED, HOLDINGS_METADATA, HOLDINGS_OPTIONAL, HOLDINGS_REQUIRED,
    check_columns, check_fund, error, info, parse_date, parse_number, warning,
)


@dataclass
class HoldingsImport:
    funds: list[Fund] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)


@dataclass
class DirectImport:
    securities: list[Security] = field(default_factory=list)
    allocations: dict[str, float] = field(default_factory=dict)
    issues: list[Issue] = field(default_factory=list)


def read_csv(data: bytes) -> tuple[pd.DataFrame, list[Issue]]:
    """Read a UTF-8 CSV as text only, so tickers and ISINs are never coerced."""
    empty = pd.DataFrame()
    if len(data) > config.MAX_UPLOAD_BYTES:
        return empty, [error("file_too_large", "File exceeds the 5 MB limit")]
    try:
        text = data.decode("utf-8-sig")
        # header=None: pandas would otherwise rename repeated columns silently.
        raw = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False, header=None,
                          skip_blank_lines=True)
    except UnicodeDecodeError:
        return empty, [error("bad_encoding", "Save the file as UTF-8 CSV and try again")]
    except (pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
        return empty, [error("unreadable_csv", f"Not a readable CSV: {exc}")]
    df = raw.iloc[1:].reset_index(drop=True).fillna("")
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in raw.iloc[0]]
    # Spreadsheets often export empty trailing columns.
    df = df.loc[:, [bool(c) or df.iloc[:, i].str.strip().any() for i, c in enumerate(df.columns)]]
    if df.apply(lambda column: column.str.contains("[\r\n]")).any(axis=None):
        return empty, [error(
            "unclosed_quote", "A cell runs over several lines, usually because of a stray quote "
            "mark. Remove line breaks and unmatched quotes")]
    df = df[df.apply(lambda row: any(str(v).strip() for v in row), axis=1)].reset_index(drop=True)
    if len(df) > config.MAX_UPLOAD_ROWS:
        return empty, [error("too_many_rows", f"More than {config.MAX_UPLOAD_ROWS:,} rows")]
    return df, []


def _row(raw: pd.Series, columns: dict[str, str]) -> dict:
    """Normalise the descriptive fields of one row."""
    def get(field_name: str) -> object:
        return raw.get(columns.get(field_name, field_name), "")

    name = norm.clean_text(get("security_name"))
    asset_class, bucket = norm.classify_asset(get("asset_class"), name)
    return {
        "security_name": name,
        "isin": norm.normalise_isin(get("isin")),
        "ticker": norm.clean_ticker(get("ticker")),
        "exchange": norm.normalise_exchange(get("exchange")),
        "country": norm.normalise_country(get("country")),
        "sector": norm.normalise_sector(get("sector")),
        "asset_class": asset_class,
        "currency": norm.clean_text(get("currency")).upper(),
        "bucket": bucket,
    }


def _is_total(row: dict) -> bool:
    return not row["isin"] and not row["ticker"] and norm.normalise_name(
        row["security_name"]) in {"TOTAL", "GRAND TOTAL", "SUBTOTAL", "SUB TOTAL"}


def _single(group: pd.DataFrame, column: str) -> tuple[str, bool]:
    """The one distinct value of a fund-level column, and whether it was consistent."""
    if column not in group:
        return "", True
    values = {norm.clean_text(v) for v in group[column]} - {""}
    return (sorted(values)[0] if values else ""), len(values) <= 1


def _parse_classification(text: str) -> Classification | None:
    return next((c for c in Classification if c.value.lower() == text.lower()), None)


def parse_holdings(
    data: bytes,
    classification: Classification | None = None,
    source: str = "",
) -> HoldingsImport:
    """Parse one or more funds. Funds with errors are reported and left out.

    `classification` is the user's declaration; when omitted the file must have
    a `classification` column. There is no default, because guessing could
    present a factsheet as a complete portfolio.
    """
    df, issues = read_csv(data)
    if issues:
        return HoldingsImport(issues=issues)
    known = HOLDINGS_REQUIRED + HOLDINGS_OPTIONAL + HOLDINGS_METADATA
    issues = check_columns(df, HOLDINGS_REQUIRED, known)
    result = HoldingsImport(issues=issues)
    if has_errors(issues):
        return result

    for isin, group in df.groupby(df["fund_isin"].map(norm.normalise_isin), sort=False):
        fund, fund_issues = _parse_fund(isin, group, classification, source)
        result.issues.extend(fund_issues)
        if fund and not has_errors(fund_issues):
            result.funds.append(fund)
    return result


def _parse_fund(
    isin: str, group: pd.DataFrame, classification: Classification | None, source: str
) -> tuple[Fund | None, list[Issue]]:
    issues: list[Issue] = []
    name = norm.clean_text(group["fund_name"].iloc[0]) or isin or "Unnamed fund"
    for column in ("fund_name", "ticker", "holdings_as_of_date", *HOLDINGS_METADATA):
        if not _single(group, column)[1]:
            issues.append(error("inconsistent_fund", f"'{column}' differs between rows", name))
    as_of = parse_date(_single(group, "holdings_as_of_date")[0])
    if as_of is None:
        issues.append(error(
            "invalid_date", "holdings_as_of_date must be YYYY-MM-DD or use a month name", name))
    label = _single(group, "classification")[0]
    declared = classification or _parse_classification(label)
    if declared is None:
        issues.append(error(
            "unclassified", "Choose a classification: "
            + ", ".join(c.value for c in Classification), name))

    rows = []
    for index, raw in group.iterrows():
        line = f"{name}, data row {index + 1}"
        row = _row(raw, {"isin": "security_isin", "ticker": "security_ticker"})
        weight = parse_number(raw["weight_pct"])
        if not row["security_name"]:
            issues.append(error("missing_name", "security_name is empty", line))
        if _is_total(row):
            issues.append(error(
                "total_row", f"'{row['security_name']}' looks like a total, not a holding. Remove "
                "the row, or add an identifier if it is a security", line))
        if weight is None:
            issues.append(error("invalid_weight", f"'{raw['weight_pct']}' is not a number", line))
            continue
        if weight < 0 and row["bucket"] is Bucket.SECURITY:
            issues.append(error("negative_weight", "Securities cannot have negative weight", line))
        elif weight < 0:
            issues.append(warning(
                "negative_weight", f"{row['security_name']} has weight {weight}%", line))
        rows.append({
            **row, "weight": weight / 100,
            "market_value": parse_number(raw.get("market_value", "")),
            "quantity": parse_number(raw.get("quantity", "")),
        })
    holdings = pd.DataFrame(rows, columns=HOLDING_COLUMNS)
    issues += _check_duplicates(holdings, name)
    unknown = holdings[(holdings["bucket"] == Bucket.OTHER) & (holdings["asset_class"] != "Other")]
    for label, lines in unknown.groupby("asset_class"):
        issues.append(warning(
            "unknown_asset_class", f"Asset class '{label}' is not recognised, so its "
            f"{lines['weight'].sum():.2%} counts as other assets, not as companies", name))
    data_source = source or _single(group, "data_source")[0]
    synthetic = declared is Classification.SYNTHETIC or "synthetic" in data_source.lower()
    issues += _check_identifiers(holdings, name, synthetic)
    if not data_source:
        issues.append(warning("missing_source", "No data source was recorded", name))
    fund = Fund(
        name=name, isin=isin, ticker=norm.clean_ticker(group["ticker"].iloc[0]),
        listing_exchange=norm.normalise_exchange(_single(group, "listing_exchange")[0]),
        domicile=norm.normalise_country(_single(group, "fund_domicile")[0]),
        geography=_single(group, "investment_geography")[0],
        as_of=as_of, classification=declared, source=data_source,
        synthetic=synthetic,
        holdings=holdings,
    )
    return fund, issues + check_fund(fund)


def _check_duplicates(h: pd.DataFrame, subject: str) -> list[Issue]:
    """An identical repeated row is an error; separate lots of one security are summed."""
    issues = []
    securities = h[h["bucket"] == Bucket.SECURITY]
    identity = ["security_name", "isin", "ticker", "exchange"]
    exact = securities[securities.duplicated([*identity, "weight", "market_value", "quantity"])]
    for name in exact["security_name"].unique():
        issues.append(error("duplicate_row", f"{name} is repeated on identical rows", subject))
    with_isin = securities[(securities["isin"] != "") & ~securities.index.isin(exact.index)]
    for isin, lots in with_isin.groupby("isin"):
        if len(lots) > 1:
            issues.append(warning(
                "duplicate_holding", f"{lots['security_name'].iloc[0]} ({isin}) appears on "
                f"{len(lots)} rows; weights are summed", subject))
    return issues


def _check_identifiers(h: pd.DataFrame, subject: str, synthetic: bool) -> list[Issue]:
    securities = h[h["bucket"] == Bucket.SECURITY]
    issues = []
    samples = securities["isin"].map(norm.is_sample_id).astype(bool)
    if samples.any() and not synthetic:
        issues.append(error(
            "sample_identifier", "Sample codes are only allowed in synthetic files", subject))
    issues += [
        warning("invalid_isin", f"{r.security_name}: ISIN '{r.isin}' fails validation and will "
                "not be matched automatically", subject)
        for r in securities[~samples].itertuples()
        if r.isin and not norm.is_valid_isin(r.isin)
    ]
    nested = securities.loc[securities["asset_class"] == "Fund", "security_name"]
    if len(nested):
        issues.append(warning(
            "nested_fund", f"Holds other funds ({', '.join(nested)}); look-through stops at one "
            "level, so these count as single securities", subject))
    missing = int((securities["isin"] == "").sum())
    if missing:
        issues.append(info("missing_isin", f"{missing} securities have no ISIN", subject))
    return issues


def parse_direct(data: bytes) -> DirectImport:
    """Parse direct positions. The total is checked by the portfolio, not here."""
    df, issues = read_csv(data)
    if issues:
        return DirectImport(issues=issues)
    issues = check_columns(df, DIRECT_REQUIRED, DIRECT_REQUIRED + DIRECT_OPTIONAL)
    result = DirectImport(issues=issues)
    if has_errors(issues):
        return result
    if df.duplicated().any():
        issues.append(error("duplicate_row", "The file contains identical repeated rows"))
    names: dict[str, str] = {}
    for index, raw in df.iterrows():
        line = f"Data row {index + 1}"
        row = _row(raw, {})
        allocation = parse_number(raw["allocation_pct"])
        if not row["security_name"]:
            issues.append(error("missing_name", "security_name is empty", line))
            continue
        if allocation is None or not 0 <= allocation <= 100:
            issues.append(error(
                "invalid_allocation", f"'{raw['allocation_pct']}' must be between 0 and 100", line))
            continue
        sample = norm.is_sample_id(row["isin"])
        if row["isin"] and not sample and not norm.is_valid_isin(row["isin"]):
            issues.append(warning(
                "invalid_isin", f"{row['security_name']}: ISIN '{row['isin']}' fails validation "
                "and will not be matched automatically", line))
        elif not row["isin"]:
            issues.append(info("missing_isin", f"{row['security_name']} has no ISIN", line))
        row["name"] = row.pop("security_name")
        security = Security(**row, synthetic=sample)
        first_name = names.setdefault(security.id, norm.normalise_name(security.name))
        if (security.isin and not sample and not norm.is_valid_isin(security.isin)
                and first_name != norm.normalise_name(security.name)):
            issues.append(error(
                "shared_identifier", f"'{security.isin}' is not a valid ISIN and is used for "
                "different names. Correct it or leave it blank", line))
            continue
        if security.id in result.allocations:
            issues.append(warning(
                "duplicate_holding", f"{security.name} appears more than once; allocations are "
                "summed", line))
        else:
            result.securities.append(security)
        result.allocations[security.id] = (
            result.allocations.get(security.id, 0.0) + allocation / 100)
    if has_errors(issues):
        return DirectImport(issues=issues)
    return result


def load_reference(
    path: Path = config.DATA_DIR / "instrument_reference.local.csv",
) -> Library:
    """Load an optional private list of real instruments. It is never committed."""
    if not path.exists():
        return Library()
    df, issues = read_csv(path.read_bytes())
    if issues:
        raise ValueError(issues[0].message)
    library = Library()
    for _, raw in df.iterrows():
        if raw["type"] == "ETF":
            library.funds[raw["isin"]] = Fund(
                name=raw["name"], isin=raw["isin"], ticker=raw["ticker"],
                listing_exchange=norm.normalise_exchange(raw["listing_exchange"]),
                domicile=raw["domicile"], geography=raw["investment_geography"])
        else:
            library.securities[raw["isin"]] = Security(
                name=raw["name"], isin=raw["isin"], ticker=raw["ticker"],
                exchange=norm.normalise_exchange(raw["listing_exchange"]),
                country=raw["domicile"], sector=raw["sector"], currency=raw["currency"])
    return library


def load_demo_library() -> Library:
    """The synthetic universe: invented companies and funds only."""
    df, _ = read_csv((config.DATA_DIR / "demo_companies.csv").read_bytes())
    library = Library()
    for _, raw in df.iterrows():
        library.securities[raw["isin"]] = Security(**raw.to_dict(), synthetic=True)
    demo = parse_holdings((config.DATA_DIR / "demo_holdings.csv").read_bytes())
    if has_errors(demo.issues):
        raise ValueError("; ".join(i.message for i in demo.issues))
    merge_funds(library, demo.funds)
    return library


def load_demo_portfolios(
    path: Path = config.DATA_DIR / "demo_portfolios.csv",
) -> dict[str, dict[str, float]]:
    df, _ = read_csv(path.read_bytes())
    portfolios: dict[str, dict[str, float]] = {}
    for _, raw in df.iterrows():
        portfolios.setdefault(raw["portfolio"], {})[raw["instrument_id"]] = (
            float(raw["allocation_pct"]) / 100)
    return portfolios


def to_safe_csv(df: pd.DataFrame) -> bytes:
    """Export CSV, neutralising text that a spreadsheet would run as a formula."""
    def guard(value: object) -> object:
        if isinstance(value, str) and value.lstrip()[:1] in ("=", "+", "-", "@"):
            return "'" + value
        return value

    safe = df.copy()
    for column in safe.columns:
        if not pd.api.types.is_numeric_dtype(safe[column]):
            safe[column] = safe[column].map(guard)
    return safe.to_csv(index=False).encode("utf-8-sig")


def merge_funds(library: Library, funds: Iterable[Fund]) -> None:
    """Add funds, keeping reference metadata that the uploaded file did not state."""
    for fund in funds:
        old = library.funds.get(fund.id)
        if old:
            fund = Fund(**{
                **fund.__dict__,
                "ticker": fund.ticker or old.ticker,
                "listing_exchange": fund.listing_exchange or old.listing_exchange,
                "domicile": fund.domicile or old.domicile,
                "geography": fund.geography or old.geography,
            })
        library.funds[fund.id] = fund
        library.securities.pop(fund.id, None)


def merge_securities(library: Library, securities: Iterable[Security]) -> None:
    """Add direct positions, keeping known details that the new file leaves blank.

    One that is really a loaded ETF stays an ETF.
    """
    for security in securities:
        if security.id in library.funds:
            continue
        old = library.securities.get(security.id)
        if old:
            kept = {k: v or getattr(old, k) for k, v in security.__dict__.items()}
            if not security.asset_class:
                kept["bucket"] = old.bucket
            security = Security(**kept)
        library.securities[security.id] = security
