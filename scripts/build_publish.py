"""Prepare the website for a real address: `python scripts/build_publish.py https://example.org/gulfxray/`.

Copies site/ to build/site and adds what needs an absolute address: canonical
links, link previews, a sitemap, and a 404 page that works at any depth. It
only writes files on this machine. It does not upload or publish anything.
"""

from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
OUTPUT = ROOT / "build" / "site"
PREVIEW = "preview.jpg"


def check_address(address: str) -> str:
    """The address with one trailing slash. Only a plain https address is accepted."""
    parts = urlsplit(address)
    if parts.scheme != "https" or not re.fullmatch(r"[\w.-]+(:\d+)?", parts.netloc, re.A) or (
            parts.query or parts.fragment or not re.fullmatch(r"[\w./~-]*", parts.path, re.A)):
        raise ValueError("Give the full address of the site, such as https://example.org/gulfxray/")
    return f"https://{parts.netloc}{parts.path.rstrip('/')}/"


def address_of(name: str, base: str) -> str:
    return base if name == "index.html" else base + name


def publish_page(name: str, html: str, base: str) -> str:
    if name == "404.html":
        # A host shows this page at whatever address was missing, so links start at the root.
        root = urlsplit(base).path
        html = re.sub(r'(href|src)="(?!https?:|data:|#)([^"]+)"', rf'\1="{root}\2"', html)
        return html.replace("<title>", '<meta name="robots" content="noindex">\n<title>', 1)
    extra = (f'<link rel="canonical" href="{address_of(name, base)}">\n'
             f'<meta property="og:url" content="{address_of(name, base)}">\n')
    if (SITE / PREVIEW).exists():
        extra += (f'<meta property="og:image" content="{base}{PREVIEW}">\n'
                  '<meta property="og:image:width" content="1200">\n'
                  '<meta property="og:image:height" content="630">\n'
                  '<meta property="og:image:alt" content="Two glass circles, each a fictional fund, '
                  'overlapping on the company they share">\n')
        html = html.replace('name="twitter:card" content="summary"',
                            'name="twitter:card" content="summary_large_image"')
    return html.replace('<link rel="preload"', extra + '<link rel="preload"', 1)


def build(address: str, output: Path = OUTPUT) -> list[str]:
    base = check_address(address)
    if output.exists():
        shutil.rmtree(output)
    shutil.copytree(SITE, output, ignore=shutil.ignore_patterns(".*"))
    pages = sorted(p.name for p in SITE.glob("*.html"))
    for name in pages:
        html = (SITE / name).read_text(encoding="utf-8")
        (output / name).write_text(publish_page(name, html, base), encoding="utf-8")
    listed = "".join(f"  <url><loc>{address_of(n, base)}</loc></url>\n"
                     for n in pages if n != "404.html")
    (output / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{listed}</urlset>\n',
        encoding="utf-8")
    return sorted(str(p.relative_to(output)) for p in output.rglob("*") if p.is_file())


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python scripts/build_publish.py https://address-of-the-site/")
    try:
        files = build(sys.argv[1])
    except ValueError as problem:
        sys.exit(str(problem))
    print(f"Wrote {len(files)} files to {OUTPUT.relative_to(ROOT)}. Nothing was uploaded.")
