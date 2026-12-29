"""The demo comes from a seed and the rules in one script, and from nothing else."""

import ast
import csv
import io

import pytest

import config
from core.data_loader import load_demo_library, load_demo_portfolios
from core.matching import build_master
from core.models import Bucket, Classification
from core.portfolio import analyse
from scripts import build_demo_data as demo


def text(rows):
    out = io.StringIO()
    csv.writer(out, lineterminator="\n").writerows(rows)
    return out.getvalue()


def test_demo_files_are_exactly_what_the_seed_draws():
    drawn = demo.draw()
    assert set(drawn) == {p.name for p in config.DATA_DIR.glob("demo_*.csv")}
    for name, rows in drawn.items():
        assert (config.DATA_DIR / name).read_text(encoding="utf-8") == text(rows), name


def test_generator_reads_nothing():
    tree = ast.parse((config.ROOT / "scripts" / "build_demo_data.py").read_text(encoding="utf-8"))
    imports = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    imports |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert imports == {"__future__", "csv", "random", "pathlib"}
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)]
    opened = [c for c in calls if getattr(c.func, "id", "") == "open"]
    assert [c.args[1].value for c in opened] == ["w"]
    assert not {getattr(c.func, "attr", "") for c in calls} & {"read_text", "read_bytes", "open",
                                                              "reader", "DictReader"}


def test_demo_can_show_what_the_site_describes():
    library, portfolios = load_demo_library(), load_demo_portfolios()
    master = build_master(library)
    a, b, top_ten, partial = library.funds.values()
    assert a.is_complete and b.is_complete and not top_ten.is_complete and not partial.is_complete
    assert top_ten.classification == Classification.TOP_TEN
    assert (master.lines_for(top_ten.isin)["bucket"] == Bucket.SECURITY).sum() == 10
    first = next(iter(portfolios.values()))
    result = analyse(first, library, master).result
    lead = result.exposures.iloc[0]["isin"]
    assert lead in first
    for fund in (a, b):  # the homepage lists each fund's seven largest holdings
        lines = master.lines_for(fund.isin).nlargest(7, "weight")
        assert f"SAMPLE:{lead}" in set(lines["key"])
    assert all(sum(p.values()) == pytest.approx(1) for p in portfolios.values())
