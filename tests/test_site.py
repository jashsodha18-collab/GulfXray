"""The website: same numbers as the Python engine, wholly synthetic, self-contained."""

import json
import re
import shutil
import subprocess
from itertools import combinations

import pytest

import config
from core.concentration import by_dimension
from core.data_loader import load_demo_library, load_demo_portfolios
from core.matching import build_master
from core.overlap import overlap
from core.portfolio import analyse, shift_allocation
from scripts.build_site_data import OUTPUT, render
from scripts.build_site_pages import page as build_page

SITE = config.ROOT / "site"
PAGES = sorted(SITE.glob("*.html"))
SCRIPT = """
import data from "./site/js/data.js";
import * as e from "./site/js/engine.js";
const out = {cases: [], overlaps: {}};
const run = (a) => { const r = e.lookThrough(a, data);
  return {r, c: e.concentration(r), group: e.groupBy(r, "group"), market: e.groupBy(r, "market")}; };
for (const p of data.portfolios) {
  out.cases.push(run(p.allocations));
  for (const id of Object.keys(p.allocations))
    for (const w of [0, 0.1, 0.55]) out.cases.push(run(e.shift(p.allocations, id, w)));
}
const ids = Object.keys(data.funds);
ids.forEach((a, i) => ids.slice(i + 1).forEach((b) => { out.overlaps[a + b] = e.overlap(a, b, data); }));
console.log(JSON.stringify(out));
"""


def test_site_data_is_up_to_date():
    assert OUTPUT.read_text(encoding="utf-8") == render(), "Run scripts/build_site_data.py"


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js is not installed")
def test_browser_engine_matches_python():
    done = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=config.ROOT,
                          capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    out = json.loads(done.stdout)
    library = load_demo_library()
    master = build_master(library)
    expected = []
    for allocations in load_demo_portfolios().values():
        expected.append(allocations)
        expected += [shift_allocation(allocations, i, w) for i in allocations for w in (0, .1, .55)]
    assert len(out["cases"]) == len(expected)
    for got, allocations in zip(out["cases"], expected):
        want = analyse(allocations, library, master)
        assert sum(p["exposure"] for p in got["r"]["parts"]) == pytest.approx(1)
        for column in ("total", "direct", "indirect"):
            table = want.result.exposures.set_index("isin")[column].to_dict()
            assert {c["id"]: c[column] for c in got["r"]["companies"]} == pytest.approx(table)
        assert got["r"]["undisclosed"] == pytest.approx(want.result.undisclosed, abs=1e-12)
        assert got["c"]["hhiLow"] == pytest.approx(want.concentration.hhi_low)
        assert got["c"]["hhiHigh"] == pytest.approx(want.concentration.hhi_high)
        for field, dimension in (("group", "Sector"), ("market", "Exchange")):
            table = by_dimension(want.result, dimension).set_index("group")["total"].to_dict()
            assert {g["name"]: g["total"] for g in got[field]} == pytest.approx(table)
    for a, b in combinations(library.funds.values(), 2):
        got, want = out["overlaps"][a.isin + b.isin], overlap(a, b, master)
        assert got["value"] == pytest.approx(want.value)
        assert got["observedOnly"] == want.is_observed_only
        assert len(got["shared"]) == len(want.shared)


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js is not installed")
@pytest.mark.parametrize("script", sorted((SITE / "js").glob("*.js")), ids=lambda p: p.name)
def test_script_parses(script, tmp_path):
    module = tmp_path / "script.mjs"  # the suffix makes Node read it as a module
    module.write_text(script.read_text(encoding="utf-8"), encoding="utf-8")
    done = subprocess.run(["node", "--check", str(module)], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


@pytest.mark.parametrize("name", ["demo", "home"])
def test_every_element_a_script_uses_is_on_its_page(name):
    script = (SITE / "js" / f"{name}.js").read_text(encoding="utf-8")
    page = (SITE / ("index.html" if name == "home" else "demo.html")).read_text(encoding="utf-8")
    used = re.findall(r'\$\("([\w-]+)"\)|querySelector\("#([\w-]+)"\)', script)
    assert used
    for identifier in {a or b for a, b in used}:
        assert f'id="{identifier}"' in page, identifier


def test_pages_are_up_to_date():
    for page in PAGES:
        assert page.read_text(encoding="utf-8") == build_page(page.name), "Run build_site_pages.py"


def test_expected_pages_exist():
    assert [p.name for p in PAGES] == ["404.html", "demo.html", "index.html", "methodology.html"]


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_page_is_self_contained_and_collects_nothing(page):
    html = page.read_text(encoding="utf-8")
    assert "default-src 'none'" in html
    assert not re.search(r"<(form|textarea|iframe)\b|type=\"(file|text|email|password)\"", html)
    assert "synthetic" in html.lower() and "not investment advice" in html.lower()
    for attribute, target in re.findall(r'(src|href)="([^"#]+)', html):
        if target.startswith("http"):
            assert attribute == "href" and target.startswith(
                "https://github.com/jashsodha18-collab/GulfXray")
        elif not target.startswith("data:"):
            assert (SITE / target).exists(), target


def css():
    return (SITE / "css" / "site.css").read_text(encoding="utf-8")


def test_glass_is_solid_unless_blur_is_supported():
    base, enhanced = css().split("@supports", 1)
    assert "backdrop-filter" not in base
    assert "background: var(--glass-solid)" in base
    assert "backdrop-filter: blur" in enhanced


def test_motion_and_transparency_preferences_are_respected():
    text = css()
    for feature in ("prefers-reduced-motion", "prefers-reduced-transparency", "prefers-contrast",
                    "forced-colors"):
        assert feature in text
    outside = re.sub(r"@media \(prefers-reduced-motion: no-preference\) \{.*?\n\}", "", text, flags=re.S)
    assert "transition:" not in outside and "animation:" not in outside
    for name in ("ui.js", "home.js"):
        script = (SITE / "js" / name).read_text(encoding="utf-8")
        assert "calm()" in script and "prefers-reduced-motion" in (SITE / "js/ui.js").read_text()


def luminance(color):
    channels = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in channels]
    return .2126 * linear[0] + .7152 * linear[1] + .0722 * linear[2]


@pytest.mark.parametrize("text,surface", [
    ("ink", "nacre"), ("ink", "bright"), ("ink", "quiet"), ("ink", "direct"), ("ink-soft", "nacre"),
    ("ink-soft", "bright"), ("on-deep", "deep"), ("on-deep", "glass-solid"), ("on-deep-soft", "shoal"),
    ("on-deep-soft", "abyss"), ("bright", "fund-a"), ("bright", "fund-b")])
def test_text_colours_meet_wcag_aa(text, surface):
    colors = dict(re.findall(r"--([\w-]+): (#[0-9a-f]{6});", css()))
    a, b = sorted((luminance(colors[text]), luminance(colors[surface])), reverse=True)
    assert (a + .05) / (b + .05) >= 4.5


def test_homepage_figures_are_never_typed_by_hand():
    """Every figure on the homepage comes from the engine, through a {{name}} token."""
    source = (config.ROOT / "site_src" / "index.html").read_text(encoding="utf-8")
    assert not re.search(r"\d(\.\d+)?%", source)


def test_scripts_make_no_requests_and_store_nothing():
    for script in (SITE / "js").glob("*.js"):
        text = script.read_text(encoding="utf-8")
        assert not re.search(r"fetch\(|XMLHttp|WebSocket|sendBeacon|localStorage|sessionStorage"
                             r"|document\.cookie|innerHTML|eval\(", text), script.name


def test_page_templates_are_not_in_the_folder_a_host_would_publish():
    assert not any("{{" in p.read_text(encoding="utf-8") for p in SITE.rglob("*.html"))
