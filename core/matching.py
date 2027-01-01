"""Deterministic security matching.

Priority: (1) exact ISIN, (2) exact ticker and exchange when an ISIN is
missing, (3) exact normalised name when unambiguous. There is no fuzzy
matching, and two different ISINs are never merged. Anything uncertain stays
separate and is reported, so errors lean towards under-merging.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

import pandas as pd

from core.models import TEXT_COLUMNS, Bucket, Issue, Library
from core.normalisation import is_sample_id, is_valid_isin, normalise_name
from core.validation import info, warning

ATTRIBUTES = ["security_name", "isin", "ticker", "exchange", "country", "sector", "asset_class"]


@dataclass(frozen=True)
class ManualMapping:
    """A user decision that one unresolved identity is a given ISIN."""

    source_key: str
    target_isin: str
    reason: str
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds"))


@dataclass
class SecurityMaster:
    """Every position line with a resolved `key`, plus one attribute row per key."""

    lines: pd.DataFrame
    securities: pd.DataFrame
    issues: list[Issue]

    def lines_for(self, instrument_id: str) -> pd.DataFrame:
        return self.lines[self.lines["instrument"] == instrument_id]


def check_mapping(mapping: ManualMapping) -> str | None:
    """Return why a mapping is not allowed, or None when it is acceptable."""
    if not is_valid_isin(mapping.target_isin):
        return "The target must be a valid ISIN"
    if mapping.source_key.startswith(("ISIN:", "SAMPLE:")):
        return "Securities with a valid ISIN cannot be merged into another ISIN"
    if not mapping.reason.strip():
        return "A reason is required for the audit trail"
    return None


def _collect(library: Library) -> pd.DataFrame:
    """One row per direct security and per fund holding, for the whole library."""
    direct = [
        {
            "instrument": s.id, "is_direct": True, "synthetic": s.synthetic, "weight": 1.0,
            "security_name": s.name, "isin": s.isin, "ticker": s.ticker,
            "exchange": s.exchange, "country": s.country, "sector": s.sector,
            "asset_class": s.asset_class, "currency": s.currency, "bucket": s.bucket,
        }
        for s in library.securities.values()
    ]
    columns = ["instrument", "is_direct", "synthetic", "weight", *TEXT_COLUMNS, "bucket"]
    frames = [pd.DataFrame(direct, columns=columns)]
    for fund in library.funds.values():
        if fund.has_holdings:
            frames.append(fund.holdings.assign(
                instrument=fund.id, is_direct=False, synthetic=fund.synthetic)[columns])
    return pd.concat([f for f in frames if not f.empty] or frames[:1], ignore_index=True)


def build_master(library: Library, mappings: list[ManualMapping] | None = None) -> SecurityMaster:
    """Resolve identities across the entire library.

    Matching covers everything loaded, not only what is allocated, so a
    security keeps the same key when a scenario changes the allocations.
    """
    lines = _collect(library)
    issues: list[Issue] = []
    lines["name_key"] = lines["security_name"].map(normalise_name)
    lines["key"], lines["method"] = "", ""

    is_security = lines["bucket"] == Bucket.SECURITY
    for i in lines.index[~is_security]:
        bucket = Bucket(lines.at[i, "bucket"]).value  # pandas may store plain text
        lines.at[i, "key"] = f"{bucket.upper()}:{lines.at[i, 'name_key']}"
        lines.at[i, "method"] = "Not a security"

    by_ticker: dict[tuple[str, str], set[str]] = {}
    by_name: dict[str, set[str]] = {}
    key_tickers: dict[str, set[tuple[str, str]]] = {}
    stated: dict[str, tuple[set[str], set[str]]] = {}  # every ticker and exchange seen per key

    def conflicts(key: str, row: pd.Series) -> bool:
        """True when the row states a ticker or exchange that the key does not have."""
        return any(row[c] and seen and row[c] not in seen
                   for c, seen in zip(("ticker", "exchange"), stated.get(key, (set(), set()))))

    def register(i: int, key: str, method: str) -> None:
        row = lines.loc[i]
        lines.at[i, "key"], lines.at[i, "method"] = key, method
        for column, seen in zip(("ticker", "exchange"), stated.setdefault(key, (set(), set()))):
            if row[column]:
                seen.add(row[column])
        if row["ticker"] and row["exchange"]:
            by_ticker.setdefault((row["ticker"], row["exchange"]), set()).add(key)
            key_tickers.setdefault(key, set()).add((row["ticker"], row["exchange"]))
        if row["name_key"]:
            by_name.setdefault(row["name_key"], set()).add(key)

    # Pass 1: exact ISIN. A failed check digit is kept apart, never merged.
    has_isin = is_security & (lines["isin"] != "")
    for i in lines.index[has_isin]:
        isin = lines.at[i, "isin"]
        if is_valid_isin(isin):
            register(i, f"ISIN:{isin}", "ISIN")
        elif is_sample_id(isin) and lines.at[i, "synthetic"]:
            register(i, f"SAMPLE:{isin}", "Sample code")
    issues += _ticker_conflicts(by_ticker, key_tickers)
    for i in lines.index[has_isin & (lines["key"] == "")]:
        # The name is part of the key: placeholders such as "TBC" are shared by unrelated rows.
        lines.at[i, "key"] = f"UNVERIFIED:{lines.at[i, 'isin']}|{lines.at[i, 'name_key']}"
        lines.at[i, "method"] = "Unverified ISIN"

    # Pass 2: exact ticker and exchange. Rows still open afterwards go to names.
    open_rows = is_security & (lines["isin"] == "")
    matched, unmatched = [], []
    for i in lines.index[open_rows]:
        row = lines.loc[i]
        pair = (row["ticker"], row["exchange"])
        found = by_ticker.get(pair, set()) if all(pair) else set()
        if len(found) == 1:
            matched.append((i, next(iter(found))))
        elif len(found) > 1:
            _ambiguous(lines, i, issues, f"ticker {pair[0]} on {pair[1]}", len(found))
        else:
            unmatched.append(i)
    for i, key in matched:
        lines.at[i, "key"], lines.at[i, "method"] = key, "Ticker + exchange"

    # Pass 3: exact normalised name. Rows that carry a ticker go first so that
    # name-only rows can match them regardless of file order, then rows with either.
    complete = [i for i in unmatched if lines.at[i, "ticker"] and lines.at[i, "exchange"]]
    # Sorted by what they state, so the order files were loaded in cannot change a match.
    def order(i: int) -> tuple:
        ticker, exchange = lines.at[i, "ticker"], lines.at[i, "exchange"]
        return not (ticker or exchange), not ticker, ticker, exchange

    partial = sorted((i for i in unmatched if i not in set(complete)), key=order)
    isin_names = {name: set(keys) for name, keys in by_name.items()}
    for i in complete:
        row = lines.loc[i]
        pair = (row["ticker"], row["exchange"])
        found = isin_names.get(row["name_key"], set())
        if len(found) > 1:
            _ambiguous(lines, i, issues, "its name", len(found))
            continue
        if found:
            key = next(iter(found))
            if key_tickers.get(key) or conflicts(key, row):
                issues.append(warning(
                    "conflicting_ticker", f"{row['security_name']} has the same name as another "
                    f"security but is identified as {pair[0]} on {pair[1]}; kept separate",
                    row["security_name"]))
            else:
                lines.at[i, "key"], lines.at[i, "method"] = key, "Name"
                continue
        register(i, f"TICKER:{pair[0]}|{pair[1]}", "Ticker + exchange")
    for i in partial:
        row = lines.loc[i]
        found = by_name.get(row["name_key"], set())
        # A ticker or exchange is part of the key, so a saved mapping stays with its own row.
        separate = f"NAME:{row['name_key']}"
        if row["ticker"] or row["exchange"]:
            separate += f"|{row['ticker']}|{row['exchange']}"
            found = {k for k in found if not conflicts(k, row)} or found
        clash = bool(found) and all(conflicts(k, row) for k in found)
        if separate in found:
            key, clash = separate, False
        elif len(found) > 1 and not clash:
            _ambiguous(lines, i, issues, "its name", len(found))
            continue
        else:
            key = next(iter(found)) if found else separate
        if clash:
            issues.append(warning(
                "conflicting_ticker", f"{row['security_name']} shares a name with another "
                "security but its ticker or exchange differs; kept separate",
                row["security_name"]))
            key = separate
        register(i, key, "Name" if found and not clash else "Unmatched name")

    _apply_mappings(lines, mappings or [], issues)
    _distinguish(lines, library)
    securities, attribute_issues = _attributes(lines)
    return SecurityMaster(lines, securities, issues + attribute_issues)


def _ambiguous(lines: pd.DataFrame, i: int, issues: list[Issue], basis: str, count: int) -> None:
    row = lines.loc[i]
    # The instrument is part of the key: two funds may mean different securities by one name.
    identity = "|".join([row["name_key"], row["ticker"], row["exchange"], row["instrument"]])
    lines.at[i, "key"] = f"AMBIGUOUS:{identity}"
    lines.at[i, "method"] = "Ambiguous"
    issues.append(warning(
        "ambiguous_match", f"{row['security_name']} could be any of {count} securities by "
        f"{basis}; kept separate until mapped manually", row["security_name"]))


def _distinguish(lines: pd.DataFrame, library: Library) -> None:
    """Add detail to the method of unresolved securities that would otherwise read the same.

    They are picked from a list by name and method, so two equal entries could be confused.
    """
    unresolved = lines[(lines["bucket"] == Bucket.SECURITY)
                       & ~lines["key"].str.startswith(("ISIN:", "SAMPLE:"))]
    entries = unresolved.drop_duplicates("key")
    same = entries.duplicated(["security_name", "method"], keep=False)
    for _, row in entries[same].iterrows():
        detail = [row["isin"], row["ticker"], row["exchange"],
                  "held directly" if row["is_direct"] else library.funds[row["instrument"]].name,
                  row["instrument"]]
        lines.loc[lines["key"] == row["key"], "method"] = ", ".join(
            [row["method"], *dict.fromkeys(d for d in detail if d)])


def _ticker_conflicts(
    by_ticker: dict[tuple[str, str], set[str]], key_tickers: dict[str, set[tuple[str, str]]]
) -> list[Issue]:
    issues = []
    for (ticker, exchange), keys in by_ticker.items():
        if len(keys) > 1:
            issues.append(warning(
                "ticker_multiple_isins", f"{ticker} on {exchange} is used with "
                f"{len(keys)} different ISINs; they are kept separate", ticker))
    for key, pairs in key_tickers.items():
        for exchange in {x for _, x in pairs}:
            tickers = sorted(t for t, x in pairs if x == exchange)
            if len(tickers) > 1:
                issues.append(warning(
                    "conflicting_ticker", f"{key.partition(':')[2]} has tickers {', '.join(tickers)} on "
                    f"{exchange}; merged because the identifier is identical", key))
    return issues


def _apply_mappings(
    lines: pd.DataFrame, mappings: list[ManualMapping], issues: list[Issue]
) -> None:
    for mapping in mappings:
        problem = check_mapping(mapping)
        if problem:
            issues.append(warning("mapping_rejected", problem, mapping.source_key))
            continue
        rows = lines["key"] == mapping.source_key
        if not rows.any():
            issues.append(info(
                "mapping_unused", "This mapping matches nothing loaded", mapping.source_key))
            continue
        lines.loc[rows, "key"] = f"ISIN:{mapping.target_isin}"
        lines.loc[rows, "method"] = "Manual mapping"


def _attributes(lines: pd.DataFrame) -> tuple[pd.DataFrame, list[Issue]]:
    """First stated value per attribute wins; disagreements are reported."""
    issues, rows = [], []
    for key, group in lines.groupby("key", sort=False):
        row = {"key": key, "bucket": group["bucket"].iloc[0]}
        ordered = group.sort_values(
            "method", key=lambda m: ~m.isin(["ISIN", "Sample code"]), kind="stable") if len(group) > 1 else group
        for attribute in ATTRIBUTES:
            values = [v for v in ordered[attribute] if v]
            row[attribute] = values[0] if values else ""
            if attribute in ("sector", "country", "exchange", "asset_class") and len(set(values)) > 1:
                issues.append(info(
                    f"conflicting_{attribute}", f"{row['security_name']}: files disagree on "
                    f"{attribute.replace('_', ' ')} ({', '.join(sorted(set(values)))}); using '{values[0]}'",
                    row["security_name"]))
        if key.startswith("ISIN:"):
            row["isin"] = key[5:]
        rows.append(row)
    return pd.DataFrame(rows, columns=["key", "bucket", *ATTRIBUTES]).set_index("key"), issues
