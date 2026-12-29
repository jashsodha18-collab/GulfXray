"""Draw the synthetic demo from a fixed random seed: `python scripts/build_demo_data.py`.

This script reads no files and makes no requests. Its only inputs are the seed
and the word lists and rules below, so anyone can check where the demo comes
from by running it again. Names, industries, markets, fund membership, weights,
dates and portfolios are all drawn at random. The rules only make the demo able
to show the method: for example, two funds must share a company.
"""

from __future__ import annotations

import csv
import random
from pathlib import Path

SEED = 20261229
DATA = Path(__file__).resolve().parent.parent / "data"

WORDS = ["Acorn", "Almanac", "Button", "Candle", "Clover", "Cobalt", "Comet", "Compass", "Domino",
         "Feather", "Fiddle", "Hazel", "Juniper", "Kettle", "Kite", "Lemon", "Maple", "Marble",
         "Mosaic", "Nutmeg", "Origami", "Paper", "Parasol", "Pebble", "Plum", "Ribbon", "Saddle",
         "Teacup", "Thimble", "Tulip", "Velvet", "Walnut", "Whistle", "Yarrow"]
INDUSTRIES = {
    "Banks & lending": ["Bank", "Lending"], "Homes & land": ["Homes", "Estates"],
    "Oil & gas": ["Gas", "Fuels"], "Power & water": ["Power", "Water"],
    "Transport": ["Freight", "Airways"], "Shops": ["Stores", "Grocers"],
    "Phones & internet": ["Telecom", "Networks"], "Factories": ["Works", "Tools"],
    "Hospitals & medicine": ["Clinics", "Medicines"], "Chemicals": ["Chemicals", "Paints"],
    "Software & chips": ["Software", "Chips"],
}
UAE = "United Arab Emirates"
GCC = {"Bahrain": "BHD", "Kuwait": "KWD", "Oman": "OMR", "Qatar": "QAR", "Saudi Arabia": "SAR"}
WORLD = {"Canada": "CAD", "France": "EUR", "Japan": "JPY", "United Kingdom": "GBP",
         "United States": "USD"}
UAE_MARKETS = ["SAMPLE-DXB", "SAMPLE-AUH"]
MARKETS = [*UAE_MARKETS, "SAMPLE-GCC", "SAMPLE-INT"]
STEP = 5  # weights are drawn in units of 0.2%, so every exposure is exact to two decimals


def shares(rng: random.Random, count: int, total: int, low: int, high: int) -> list[int]:
    """`count` random whole numbers from low to high that add up to total, largest first."""
    while True:
        cuts = sorted(rng.sample(range(1, total), count - 1))
        parts = [b - a for a, b in zip([0, *cuts], [*cuts, total])]
        if low <= min(parts) and max(parts) <= high:
            return sorted(parts, reverse=True)


def draw() -> dict[str, list[list]]:
    rng = random.Random(SEED)
    words = rng.sample(WORDS, len(WORDS))

    # Companies: industry and market are independent draws.
    regions = [UAE] * rng.randint(12, 15) + ["GCC"] * rng.randint(5, 7) + ["World"] * rng.randint(6, 8)
    companies = []
    for number, region in enumerate(regions, 1):
        industry = rng.choice(list(INDUSTRIES))
        if region == UAE:
            country, currency, market = UAE, "AED", rng.choice(UAE_MARKETS)
        else:
            country, currency = rng.choice(list((GCC if region == "GCC" else WORLD).items()))
            market = "SAMPLE-GCC" if region == "GCC" else "SAMPLE-INT"
        companies.append({
            "name": f"Sample {words.pop()} {rng.choice(INDUSTRIES[industry])}",
            "ticker": f"SMP{number:02}", "isin": f"SAMPLE-C{number:02}", "exchange": market,
            "country": country, "sector": industry, "currency": currency, "region": region})
    pool = {r: [c for c in companies if c["region"] == r] for r in (UAE, "GCC", "World")}

    # Membership. Two companies are in both UAE funds, among each fund's five largest.
    shared = rng.sample(pool[UAE], 2)
    others = [c for c in pool[UAE] if c not in shared]

    def uae_members() -> list[dict]:
        members = rng.sample(others, rng.randint(7, len(others) - 1))
        for company in shared:
            members.insert(rng.randint(0, 3), company)
        return members

    local, abroad = rng.randint(3, 5), rng.randint(5, len(pool["World"]))
    ten = rng.sample(pool["GCC"], 10 - local) if len(pool["GCC"]) >= 10 - local else pool["GCC"][:]
    ten += rng.sample(pool[UAE], 10 - len(ten))
    partial = (rng.sample(pool["World"], abroad)
               + rng.sample(pool[UAE] + pool["GCC"], rng.randint(2, 4)))
    funds = [("UAE", UAE, uae_members(), "Synthetic demonstration"),
             ("UAE", UAE, uae_members(), "Synthetic demonstration"),
             ("GCC", "GCC", rng.sample(ten, 10), "Top-ten factsheet"),
             ("Global", "Global", rng.sample(partial, len(partial)), "Partial holdings")]

    holdings = [["fund_name", "ticker", "fund_isin", "holdings_as_of_date", "security_name",
                 "security_isin", "weight_pct", "security_ticker", "exchange", "country", "sector",
                 "asset_class", "currency", "classification", "data_source", "listing_exchange",
                 "fund_domicile", "investment_geography"]]
    for number, (label, geography, members, kind) in enumerate(funds, 1):
        head = [f"Sample {words.pop()} {label} ETF", f"SMPF{number}", f"SAMPLE-F{number:02}",
                rng.choice(["2026-08-31", "2026-09-30", "2026-10-31", "2026-11-30"])]
        tail = [kind, "Synthetic demonstration data", rng.choice(MARKETS),
                rng.choice([UAE, *GCC, *WORLD]), geography]
        complete = kind == "Synthetic demonstration"
        extras = [("AED CASH", "Cash", "AED", rng.randint(1, 10))]
        if complete and rng.random() < 0.5:
            extras.append(("Sample index future", "Futures", "", rng.randint(1, 3)))
        if complete and rng.random() < 0.5:
            extras.append(("Dividend receivable", "Receivables", "", rng.randint(1, 3)))
        published = 100 if complete else rng.randint(40, 70)
        rest = published * STEP - sum(e[3] for e in extras)
        # Some files leave out identifiers, so the ticker and market have to be used.
        unnamed = rng.sample(members, 2) if number in (2, 3) else []
        for c, units in zip(members, shares(rng, len(members), rest, 5, 20 * STEP)):
            holdings.append([*head, c["name"], "" if c in unnamed else c["isin"],
                             f"{units / STEP:g}", c["ticker"], c["exchange"], c["country"],
                             c["sector"], "Equity", c["currency"], *tail])
        for name, asset, currency, units in extras:
            holdings.append([*head, name, "", f"{units / STEP:g}", "", "", "", "", asset, currency,
                             *tail])

    # Portfolios, in steps of 5%. The first holds both shared companies directly.
    portfolios = [["portfolio", "instrument_id", "allocation_pct"]]
    for name, fund_ids, direct in [
        ("UAE funds and shares", (1, 2), shared),
        ("GCC blend", (3, 2), rng.sample(pool[UAE], rng.randint(2, 3))),
        ("Global core with a UAE tilt", (4, 1), rng.sample(pool[UAE], 2)),
    ]:
        sizes = [5 * s for s in shares(rng, 2 + len(direct), 20, 2, 10)]
        if direct is shared:
            rng.shuffle(sizes)
        else:  # the fund that gives the portfolio its name is the largest position
            sizes = [*sizes[1:-1], sizes[0], sizes[-1]]
        ids = [c["isin"] for c in direct] + [f"SAMPLE-F{n:02}" for n in fund_ids]
        portfolios += [[name, i, s] for i, s in zip(ids, sizes)]

    columns = ["name", "ticker", "isin", "exchange", "country", "sector", "currency"]
    direct_file = rng.sample(companies, rng.randint(4, 6))
    return {
        "demo_companies.csv": [columns, *([c[k] for k in columns] for c in companies)],
        "demo_holdings.csv": holdings,
        "demo_portfolios.csv": portfolios,
        "demo_direct_positions.csv": [
            ["security_name", "ticker", "isin", "exchange", "allocation_pct", "sector",
             "asset_class", "currency", "country"],
            *([c["name"], c["ticker"], c["isin"], c["exchange"], 5 * size, c["sector"], "Equity",
               c["currency"], c["country"]]
              for c, size in zip(direct_file, shares(rng, len(direct_file), 20, 1, 10)))],
    }


if __name__ == "__main__":
    for name, rows in draw().items():
        with open(DATA / name, "w", newline="", encoding="utf-8") as file:
            csv.writer(file, lineterminator="\n").writerows(rows)
        print(f"Wrote data/{name}")
