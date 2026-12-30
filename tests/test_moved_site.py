"""The old site address keeps working for mails sent before the move."""

import sys
from pathlib import Path

import pytest

from newsletter.stages.render import SITE_URL

REPO = Path(__file__).parent.parent


@pytest.fixture
def moved(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(REPO / "scripts"))
    import build_moved_site

    out = tmp_path / "old"
    pages = build_moved_site.build(REPO / "docs", out)
    yield out, pages
    sys.modules.pop("build_moved_site", None)


def test_every_page_forwards_with_query_and_anchor(moved):
    out, pages = moved
    assert {"", "unsubscribe/", "privacy/", "search/", "issues/2026-W48/"} <= set(pages)
    for rel in pages:
        text = (out / rel / "index.html").read_text(encoding="utf-8")
        assert f'location.replace("{SITE_URL}{rel}" + location.search + location.hash)' in text
        assert f'<a id="go" href="{SITE_URL}{rel}">' in text
        # The 구독 해지 token must not leave in a Referer header.
        assert '<meta name="referrer" content="no-referrer">' in text


def test_pictures_and_welcome_stay(moved):
    out, _ = moved
    for top in ("assets", "welcome"):
        old = {
            p.relative_to(REPO / "docs"): p.read_bytes()
            for p in (REPO / "docs" / top).rglob("*")
            if p.is_file()
        }
        assert old
        assert {p: (out / p).read_bytes() for p in old} == old
    assert (out / "404.html").is_file() and (out / ".nojekyll").is_file()
