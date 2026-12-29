"""Application-wide constants. No secrets belong in this file."""

from pathlib import Path

APP_NAME = "GulfXray"
APP_TAGLINE = "UAE & GCC Portfolio Intelligence"

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
DOCS_DIR = ROOT / "docs"

# Portfolio rules
MIN_INSTRUMENTS = 2
MAX_INSTRUMENTS = 20
ALLOCATION_TOLERANCE = 0.0001  # 0.01 percentage points, as a decimal

# Holdings-file rules (decimal weights)
MAX_DISCLOSED_WEIGHT = 1.01  # allows for rounding in published files
COMPLETE_COVERAGE = 0.99  # below this a file is never called complete
STALE_AFTER_DAYS = 90
DATE_GAP_WARNING_DAYS = 31

# Upload limits
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_UPLOAD_ROWS = 20_000

NOT_DISCLOSED = "Not disclosed"

DISCLAIMER = (
    "GulfXray is an analytical and educational tool. It describes exposure; it does "
    "not provide investment advice or recommend buying or selling any security."
)


class Palette:
    """Dark palette. BLUE/GOLD validated for colour-vision deficiency on SURFACE."""

    PAGE = "#0b0f15"
    SURFACE = "#121821"
    BORDER = "#232c39"
    GRID = "#222a36"
    AXIS = "#3a4555"
    INK = "#e8ecf2"
    MUTED = "#98a3b3"
    BLUE = "#338ced"  # indirect / default single series
    GOLD = "#d28e05"  # direct
    NEUTRAL = "#4a5668"  # undisclosed or not applicable
    SEQUENTIAL = ["#121821", "#0e3d7e", "#1b64be", "#338ced", "#84b9f3", "#cce3fd"]
