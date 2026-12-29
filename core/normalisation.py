"""Deterministic clean-up of identifiers and labels. No guessing, no fuzzy logic."""

from __future__ import annotations

import csv
import re
import unicodedata

import config
from core.models import Bucket

MISSING_TOKENS = {"", "-", "--", "N/A", "NA", "NAN", "NONE", "NULL", "NOT AVAILABLE"}

# Tokens dropped only from the END of a name. Share-class wording is never dropped.
LEGAL_SUFFIXES = {
    "PJSC", "PSC", "JSC", "QPSC", "QSC", "KSCP", "KSC", "SJSC", "SAOG", "BSC",
    "PLC", "LTD", "LIMITED", "INC", "LLC",
}

EXCHANGE_ALIASES = {
    "DFM": "DFM", "XDFM": "DFM", "DUBAI FINANCIAL MARKET": "DFM",
    "ADX": "ADX", "XADS": "ADX", "ABU DHABI SECURITIES EXCHANGE": "ADX",
    "ABU DHABI SECURITIES MARKET": "ADX",
    "NASDAQ DUBAI": "NASDAQ DUBAI", "DIFX": "NASDAQ DUBAI",
    "TADAWUL": "TADAWUL", "XSAU": "TADAWUL", "SAUDI EXCHANGE": "TADAWUL",
    "SAUDI STOCK EXCHANGE": "TADAWUL",
    "QSE": "QSE", "DSMD": "QSE", "QATAR EXCHANGE": "QSE", "QATAR STOCK EXCHANGE": "QSE",
    "BOURSA KUWAIT": "BOURSA KUWAIT", "XKUW": "BOURSA KUWAIT",
    "KUWAIT STOCK EXCHANGE": "BOURSA KUWAIT",
    "BHB": "BHB", "XBAH": "BHB", "BAHRAIN BOURSE": "BHB",
    "MSX": "MSX", "XMUS": "MSX", "MUSCAT STOCK EXCHANGE": "MSX",
    "MUSCAT SECURITIES MARKET": "MSX",
    "NASDAQ": "NASDAQ", "XNAS": "NASDAQ",
    "NYSE": "NYSE", "XNYS": "NYSE", "NEW YORK STOCK EXCHANGE": "NYSE",
    "LSE": "LSE", "XLON": "LSE", "LONDON STOCK EXCHANGE": "LSE",
}
# Sample market codes used only by the synthetic demo.
SAMPLE_EXCHANGES = {
    "SAMPLE-DXB": "Dubai market (sample)", "SAMPLE-AUH": "Abu Dhabi market (sample)",
    "SAMPLE-GCC": "Other GCC", "SAMPLE-INT": "International",
}
OTHER_GCC_EXCHANGES = {"NASDAQ DUBAI", "TADAWUL", "QSE", "BOURSA KUWAIT", "BHB", "MSX"}

COUNTRY_ALIASES = {
    "UAE": "United Arab Emirates", "AE": "United Arab Emirates",
    "SA": "Saudi Arabia", "KSA": "Saudi Arabia", "QA": "Qatar", "KW": "Kuwait",
    "BH": "Bahrain", "OM": "Oman", "US": "United States", "USA": "United States",
    "GB": "United Kingdom", "UK": "United Kingdom", "IE": "Ireland",
}

SECTOR_ALIASES: dict[str, str] = {}  # filled below from an optional local file

ASSET_CLASSES = {
    "EQUITY": ("Equity", Bucket.SECURITY), "EQUITIES": ("Equity", Bucket.SECURITY),
    "STOCK": ("Equity", Bucket.SECURITY), "COMMON STOCK": ("Equity", Bucket.SECURITY),
    "FIXED INCOME": ("Fixed Income", Bucket.SECURITY),
    "BOND": ("Fixed Income", Bucket.SECURITY), "SUKUK": ("Fixed Income", Bucket.SECURITY),
    "ETF": ("Fund", Bucket.SECURITY), "FUND": ("Fund", Bucket.SECURITY),
    "CASH": ("Cash", Bucket.CASH), "MONEY MARKET": ("Cash", Bucket.CASH),
    "CASH AND EQUIVALENTS": ("Cash", Bucket.CASH),
    "CASH COLLATERAL AND MARGINS": ("Cash", Bucket.CASH),
    "DERIVATIVE": ("Derivatives", Bucket.DERIVATIVE),
    "DERIVATIVES": ("Derivatives", Bucket.DERIVATIVE),
    "FUTURE": ("Derivatives", Bucket.DERIVATIVE), "FUTURES": ("Derivatives", Bucket.DERIVATIVE),
    "FORWARD": ("Derivatives", Bucket.DERIVATIVE), "FORWARDS": ("Derivatives", Bucket.DERIVATIVE),
    "OPTION": ("Derivatives", Bucket.DERIVATIVE), "OPTIONS": ("Derivatives", Bucket.DERIVATIVE),
    "SWAP": ("Derivatives", Bucket.DERIVATIVE), "SWAPS": ("Derivatives", Bucket.DERIVATIVE),
    "OTHER": ("Other", Bucket.OTHER), "OTHER ASSETS": ("Other", Bucket.OTHER),
    "RECEIVABLE": ("Other", Bucket.OTHER), "RECEIVABLES": ("Other", Bucket.OTHER),
}
CASH_NAMES = re.compile(r"^(?:[A-Z]{3} )?CASH(?: [A-Z]{3})?$|^CASH AND CASH EQUIVALENTS$")


def _load_sector_aliases() -> dict[str, str]:
    """Optional private table (label,use) for merging a provider's sector spellings."""
    path = config.DATA_DIR / "sector_aliases.local.csv"
    if not path.exists():
        return {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return {row["label"].upper(): row["use"] for row in csv.DictReader(handle)}


def clean_text(value: object) -> str:
    """Trim, collapse whitespace and turn placeholder text into an empty string."""
    text = re.sub(r"\s+", " ", str(value if value is not None else "")).strip()
    return "" if text.upper() in MISSING_TOKENS else text


def clean_ticker(value: object) -> str:
    """Trim and upper-case. "NA" is kept: it is a real ticker on some exchanges."""
    text = re.sub(r"\s+", " ", str(value if value is not None else "")).strip().upper()
    return "" if text in MISSING_TOKENS - {"NA"} else text


def normalise_isin(value: object) -> str:
    return clean_text(value).upper().replace(" ", "")


def isin_check_digit(body: str) -> int:
    """Luhn check digit for the first 11 characters of an ISIN."""
    digits = "".join(str(int(c, 36)) for c in body)
    total = 0
    for i, char in enumerate(reversed(digits)):
        n = int(char) * (2 if i % 2 == 0 else 1)
        total += n // 10 + n % 10
    return (10 - total % 10) % 10


def is_valid_isin(isin: str) -> bool:
    if not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}[0-9]", isin):
        return False
    return isin_check_digit(isin[:11]) == int(isin[11])


def is_sample_id(identifier: str) -> bool:
    """Codes for invented securities and funds. They can never pass as an ISIN."""
    return bool(re.fullmatch(r"SAMPLE-[CF]\d{2}", identifier))


def normalise_exchange(value: object) -> str:
    text = clean_text(value).upper()
    return EXCHANGE_ALIASES.get(text, text)


def exchange_group(exchange: str) -> str:
    if not exchange:
        return "Not disclosed"
    if exchange in SAMPLE_EXCHANGES:
        return SAMPLE_EXCHANGES[exchange]
    if exchange in ("DFM", "ADX"):
        return exchange
    return "Other GCC" if exchange in OTHER_GCC_EXCHANGES else "International"


def normalise_name(value: object) -> str:
    """Comparable form of a security name; share-class wording is preserved."""
    text = unicodedata.normalize("NFKD", clean_text(value))
    text = "".join(c for c in text if not unicodedata.combining(c)).upper()
    text = text.replace(".", "").replace("'", "").replace("&", " AND ")
    tokens = re.sub(r"[^\w]+", " ", text).split()
    while len(tokens) > 1 and tokens[-1] in LEGAL_SUFFIXES:
        tokens.pop()
    return " ".join(tokens)


def _label(value: object, aliases: dict[str, str]) -> str:
    text = clean_text(value)
    if text.upper() in aliases:
        return aliases[text.upper()]
    return text.title() if text.isupper() or text.islower() else text


def normalise_sector(value: object) -> str:
    return _label(value, SECTOR_ALIASES)


def normalise_country(value: object) -> str:
    return _label(value, COUNTRY_ALIASES)


def classify_asset(asset_class: object, name: str) -> tuple[str, Bucket]:
    """Map a disclosed asset class to a bucket.

    An undisclosed asset class stays undisclosed; only literal cash lines
    ("USD CASH") are recognised by name. An unknown label is not assumed to be
    a security.
    """
    text = clean_text(asset_class)
    if text:
        return ASSET_CLASSES.get(text.upper(), (text, Bucket.OTHER))
    if CASH_NAMES.match(clean_text(name).upper()):
        return "Cash", Bucket.CASH
    return "", Bucket.SECURITY


SECTOR_ALIASES.update(_load_sector_aliases())
