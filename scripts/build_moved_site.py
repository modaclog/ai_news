"""Build the page set that stays at the old site address after the move.

Mails sent before the move link to the old address: pictures, 구독 해지, issue pages.
GitHub Pages does not forward an address when a repository moves, so the old address
keeps the pictures and sends every page to the same page on the new site, with the
query (?t=... of 구독 해지) and the #anchor kept. welcome/latest.json stays as it was,
for the Apps Script version that still reads the old address.

Usage: python scripts/build_moved_site.py <old docs dir> <output dir>
"""

import html
import json
import shutil
import sys
from pathlib import Path

from newsletter.stages.render import BRAND, SITE_URL

PAGE = """<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta name="robots" content="noindex">
<title>{brand}</title>
{canonical}<script>location.replace({target} + location.search + location.hash)</script>
</head>
<body style="font-family:sans-serif;text-align:center;padding:64px 16px">
<p>{brand} 주소가 바뀌었어요.</p>
<p><a id="go" href="{href}">새 주소로 가기</a></p>
<script>document.getElementById("go").href += location.search + location.hash</script>
</body>
</html>
"""
# Any other old path: keep what follows /<repository>/ and open it on the new site.
ANY_PATH = "{site} + location.pathname.split('/').slice(2).join('/')"


def page(path: str) -> str:
    url = SITE_URL + path
    canonical = f'<link rel="canonical" href="{html.escape(url)}">\n'
    return PAGE.format(
        brand=html.escape(BRAND), canonical=canonical, target=json.dumps(url), href=html.escape(url)
    )


def build(old: Path, out: Path) -> list[str]:
    """Write the old address's files into a new, empty `out`. Returns the page paths."""
    out.mkdir(parents=True)
    shutil.copytree(old / "assets", out / "assets")
    shutil.copytree(old / "welcome", out / "welcome")
    (out / ".nojekyll").touch()
    pages = []
    for src in sorted(old.rglob("index.html")):
        rel = src.relative_to(old).as_posix().removesuffix("index.html")
        dst = out / rel / "index.html"
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(page(rel), encoding="utf-8")
        pages.append(rel)
    rest = PAGE.format(
        brand=html.escape(BRAND),
        canonical="",
        target=ANY_PATH.format(site=json.dumps(SITE_URL)),
        href=html.escape(SITE_URL),
    )
    (out / "404.html").write_text(rest, encoding="utf-8")
    return pages


if __name__ == "__main__":
    print(f"pages={len(build(Path(sys.argv[1]), Path(sys.argv[2])))}")
