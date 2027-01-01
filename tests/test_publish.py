"""The publishing copy: absolute addresses where needed, and nothing private or unfinished."""

import re
from xml.etree import ElementTree

import pytest

import config
from scripts.build_publish import build, check_address

BASE = "https://example.org/gulfxray/"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = tmp_path_factory.mktemp("publish") / "site"
    return out, build(BASE.rstrip("/"), out)


@pytest.mark.parametrize("address", [
    "http://example.org/", "example.org", "https://", "https://example.org/?a=1",
    'https://example.org/"><script>', "https://user:pass@example.org/", "file:///tmp"])
def test_unsuitable_addresses_are_refused(address):
    with pytest.raises(ValueError):
        check_address(address)


def test_each_page_states_its_own_address(built):
    out, _ = built
    for name, address in (("index.html", BASE), ("demo.html", BASE + "demo.html")):
        html = (out / name).read_text(encoding="utf-8")
        assert html.count(f'<link rel="canonical" href="{address}">') == 1
        assert f'property="og:url" content="{address}"' in html


def test_missing_page_works_at_any_depth(built):
    html = (built[0] / "404.html").read_text(encoding="utf-8")
    assert 'name="robots" content="noindex"' in html and "canonical" not in html
    for target in re.findall(r'(?:href|src)="([^"]+)"', html):
        assert target.startswith(("/gulfxray/", "https://github.com/", "data:", "#")), target
        if target.startswith("/gulfxray/"):
            assert (built[0] / target.removeprefix("/gulfxray/")).exists(), target


def test_sitemap_lists_the_real_pages_only(built):
    found = {e.text for e in ElementTree.parse(built[0] / "sitemap.xml").iter() if (e.text or "").strip()}
    assert found == {BASE, BASE + "demo.html", BASE + "methodology.html"}


def test_only_website_files_are_published(built):
    assert {f.rpartition(".")[2] for f in built[1]} <= {
        "html", "css", "js", "woff2", "txt", "xml", "jpg"}


def test_the_repository_copy_assumes_no_address():
    for page in (config.ROOT / "site").glob("*.html"):
        text = page.read_text(encoding="utf-8")
        assert "canonical" not in text and "og:url" not in text


def test_the_website_is_only_published_by_hand_and_after_the_tests():
    text = (config.ROOT / ".github" / "workflows" / "publish.yml").read_text(encoding="utf-8")
    assert re.findall(r"^on:.*(?:\n[ -].*)*", text, re.M) == ["on: workflow_dispatch"]
    steps = [text.index(step) for step in ("python -m pytest", "build_publish.py", "upload-pages-artifact",
                                           "deploy-pages")]
    assert steps == sorted(steps)
    check_address(re.search(r"build_publish\.py (\S+)", text)[1])
