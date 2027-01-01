"""Assemble the website's pages from site_src: `python scripts/build_site_pages.py`.

Each source file starts with a title line and a description line. The shared
frame keeps the synthetic-data notice and security policy identical everywhere.
`{{name}}` in a source file is replaced by a figure from the Python engine, so
no number on the site is typed by hand.
"""

from __future__ import annotations

import re
import sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.data_loader import load_demo_library, load_demo_portfolios  # noqa: E402
from core.matching import build_master  # noqa: E402
from core.overlap import overlap  # noqa: E402
from core.portfolio import analyse  # noqa: E402

SITE = ROOT / "site"
SOURCE = ROOT / "site_src"  # kept out of site/, which is the folder a host would publish
REPO = "https://github.com/jashsodha18-collab/GulfXray"
NAV = [("demo.html", "Demo"), ("methodology.html", "Methodology"), (REPO, "Code")]
MARK = ('<svg viewBox="0 0 38 26" aria-hidden="true"><circle cx="13" cy="13" r="11.5" fill="none" '
        'stroke="#5fcbf0" stroke-width="2"/><circle cx="25" cy="13" r="11.5" fill="none" '
        'stroke="#f58fb8" stroke-width="2"/><circle cx="19" cy="13" r="4.6" fill="#fdf7ef"/></svg>')
ICON = "data:image/svg+xml," + (
    MARK.replace('<svg viewBox="0 0 38 26" aria-hidden="true">',
                 '<svg xmlns="http://www.w3.org/2000/svg" viewBox="-2 -8 42 42">'
                 '<rect x="-2" y="-8" width="42" height="42" rx="10" fill="#04303c"/>')
    .replace("#", "%23").replace('"', "'").replace("<", "%3C").replace(">", "%3E"))


def pct(value: float, digits: int = 1) -> str:
    return f"{value * 100 + 1e-9:.{digits}f}%"


def bar(known: float) -> str:
    """Known share as a solid bar, with the undisclosed rest hatched."""
    split = pct(known, 2)
    hatch = "".join(f'<line class="hatch" x1="{x}%" x2="{x - 1.6:.1f}%" y1="0" y2="100%"/>'
                    for x in range(int(known * 100) + 3, 100, 2))
    veil = f'<rect class="veil" x="{split}" width="{pct(1 - known, 2)}" height="100%"/>{hatch}'
    return (f'<svg class="bar" aria-hidden="true"><rect class="seen" width="{split}" height="100%"/>'
            f'{veil if known < 0.9999 else ""}</svg>')


@lru_cache
def figures() -> dict[str, str]:
    library = load_demo_library()
    master = build_master(library)
    results = {n: analyse(a, library, master) for n, a in load_demo_portfolios().items()}
    first_name, first = next(iter(results.items()))
    top = first.result.exposures.iloc[0]
    parts = first.result.contributions
    parts = parts[parts["key"] == top.name]
    fund_a, fund_b = library.funds["SAMPLE-F01"], library.funds["SAMPLE-F02"]
    row = {i: parts[parts["instrument"] == i].iloc[0] for i in (fund_a.id, fund_b.id)}
    known = "\n".join(
        f'<li><div class="row"><span>{name}</span><span class="num">{pct(1 - a.result.undisclosed)} '
        f'known</span></div>{bar(1 - a.result.undisclosed)}</li>' for name, a in results.items())
    return {
        "company": top["security_name"], "fund_a": fund_a.name, "fund_b": fund_b.name,
        "total": pct(top["total"], 2), "direct": pct(top["direct"], 2),
        "indirect": pct(top["indirect"], 2),
        "alloc_a": pct(row[fund_a.id]["allocation"], 0), "alloc_b": pct(row[fund_b.id]["allocation"], 0),
        "weight_a": pct(row[fund_a.id]["weight"]), "weight_b": pct(row[fund_b.id]["weight"]),
        "part_a": pct(row[fund_a.id]["exposure"], 2), "part_b": pct(row[fund_b.id]["exposure"], 2),
        "top5": pct(first.result.exposures["total"].head(5).sum()),
        "overlap": pct(overlap(fund_a, fund_b, master).value),
        "first_portfolio": first_name,
        "least_known": max(results, key=lambda n: results[n].result.undisclosed),
        "lowest_known": pct(min(1 - a.result.undisclosed for a in results.values())),
        "known_bars": known, "bar_60": bar(0.6),
    }


def page(name: str) -> str:
    title, description, body = (SOURCE / name).read_text(encoding="utf-8").split("\n", 2)
    body = re.sub(r"\{\{(\w+)\}\}", lambda m: figures()[m.group(1)], body)
    links = "\n".join(
        f'    <li><a href="{href}"{" aria-current=page" if href == name else ""}>{label}</a></li>'
        for href, label in NAV)
    home = ' aria-current="page"' if name == "index.html" else ""
    dock = ' class="has-dock"' if name == "demo.html" else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<title>{title}</title>
<meta name="description" content="{description}">
<meta name="theme-color" content="#021f28">
<meta property="og:type" content="website">
<meta property="og:site_name" content="GulfXray">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{description}">
<meta name="twitter:card" content="summary">
<link rel="preload" href="fonts/source-sans.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="fonts/source-serif.woff2" as="font" type="font/woff2" crossorigin>
<link rel="icon" href="{ICON}">
<link rel="stylesheet" href="css/site.css">
</head>
<body{dock}>
<a class="skip" href="#main">Skip to content</a>
<div class="notice"><p class="wrap"><strong>Synthetic data.</strong> Every company, fund, code and weight on this site is fictional. This is research, not investment advice.</p></div>
<nav class="wrap nav glass" aria-label="Main">
  <a class="brand" href="index.html"{home}>{MARK}GulfXray</a>
  <ul>
{links}
  </ul>
</nav>
<main id="main" tabindex="-1">
{body.strip()}
</main>
<footer class="foot"><div class="wrap">
  <div>
    <p><strong>GulfXray</strong> is independent research on UAE and GCC portfolio exposure. It is free to read, needs no account and has no analytics or cookies of its own.</p>
    <p>All data shown is synthetic. Nothing here is investment advice or a recommendation to buy or sell.</p>
  </div>
  <ul>
    <li><a href="demo.html">Explore the demo</a></li>
    <li><a href="methodology.html">Read the methodology</a></li>
    <li><a href="{REPO}">View the code on GitHub</a></li>
  </ul>
</div></footer>
</body>
</html>
"""


if __name__ == "__main__":
    for source in sorted(SOURCE.glob("*.html")):
        (SITE / source.name).write_text(page(source.name), encoding="utf-8")
        print(f"Wrote site/{source.name}")
