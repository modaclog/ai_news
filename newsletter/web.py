"""Static web archive on GitHub Pages (WEB-01, WEB-02, D-01..D-03, D-06).

data/issues/<issue_id>.json is the source of truth (first send wins, like
topics.record). docs/issues/<issue_id>/index.html and docs/index.html are always
regenerated from it, as are docs/unsubscribe/index.html (the D-12 confirm page),
docs/privacy/index.html (the 04.1 D-05 개인정보 처리방침), docs/welcome/latest.json (the
04.1 welcome mail payload) and docs/welcome/weekly.json (the weekly mail the owner sends
from Apps Script), with no timestamps, so a re-run changes no byte. Nothing here
writes under docs/assets/ or touches the network.
"""

import json
import logging
import os
from pathlib import Path
from typing import Literal

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from newsletter import store
from newsletter.delivery import unsubscribe
from newsletter.errors import RenderTooLarge
from newsletter.schema import Issue, Item
from newsletter.stages import render

log = logging.getLogger(__name__)

_web_env = Environment(
    loader=FileSystemLoader(store.TEMPLATES_DIR / "web"),
    autoescape=select_autoescape(["html", "j2"]),
    undefined=StrictUndefined,
    keep_trailing_newline=True,
)
_web_env.filters["title_lines"] = render.title_html

# D-09, D-10: unsubscribe.UNSUBSCRIBE_ENDPOINT is the one switch. The subscribe forms and
# the nav 구독하기 button post to that same Apps Script /exec URL and render only once it
# is set; it is read at render time, never copied here.
# D-05: the privacy page is static and always published. Absolute, so pages one level
# down need no ../ handling (04.1 research Pattern 1).
PRIVACY_URL = render.SITE_URL + "privacy/"
# The consent-text version each form posts as cv. Code.gs CONSENT_VERSIONS must list it,
# and it is the privacy page 시행일 (04.1-02 contract).
CONSENT_VERSION = "2026-11-04"


def issues_dir() -> Path:
    env = os.environ.get("NEWSLETTER_ISSUES_DIR")
    return Path(env) if env else store.REPO_ROOT / "data" / "issues"


def docs_dir() -> Path:
    env = os.environ.get("NEWSLETTER_DOCS_DIR")
    return Path(env) if env else store.REPO_ROOT / "docs"


def publish(issue: Issue) -> bool:
    """Store this issue once per issue_id. True when the data file was written."""
    path = issues_dir() / f"{issue.issue_id}.json"
    if path.exists():
        return False
    store.write_json(path, issue)
    return True


def load_issues() -> list[Issue]:
    """Every published issue, newest first. One invalid file raises."""
    d = issues_dir()
    if not d.is_dir():
        return []
    issues = [Issue.model_validate(store.read_json(p)) for p in d.glob("*.json")]
    return sorted(issues, key=lambda i: i.issue_id, reverse=True)


def _model(issue: Issue, item: Item, *, latest: bool) -> dict:
    """One model in the home feed. The link lands on its card in the issue page."""
    return {
        "url": f"issues/{issue.issue_id}/#m{item.rank}",
        "title": item.title_ko,
        "type": item.ai_type,
        "slug": render.TYPE_SLUGS[item.ai_type],
        "stars": item.github_stars,
        "upvotes": item.upvotes,
        "image": item.image,  # ItemImage | None; hotlinked like the email
        "latest": latest,
    }


def card(issue: Issue) -> dict:
    """D-08: one issue. Relative url so the home page works under any Pages base."""
    date = render.date_line(issue)
    return {
        "url": f"issues/{issue.issue_id}/",
        "date": date,
        "day": date.split(" ")[0][5:],  # 11.30
        "headline": issue.headline_ko,
        "headline_lines": render.headline_lines(issue.headline_ko),
        "trend": issue.trend_ko or issue.items[0].summary_ko,
        "count": len(issue.items),
        "first": _model(issue, issue.items[0], latest=True),
    }


def _home_context(issues: list[Issue]) -> dict:
    cards = [card(i) for i in issues]
    return {
        "brand": render.BRAND,
        "cards": cards,
        "latest": cards[0] if cards else None,
        "feed": [_model(i, it, latest=i is issues[0]) for i in issues for it in i.items],
        "nav_types": render.NAV_TYPES,
        "subscribe_url": unsubscribe.UNSUBSCRIBE_ENDPOINT,  # read at call time (one switch)
        "visit_endpoint": unsubscribe.UNSUBSCRIBE_ENDPOINT,  # 누적 방문자 in the top line
        "consent_version": CONSENT_VERSION,
        "privacy_url": PRIVACY_URL,
        "archive_id": render.ARCHIVE_ANCHOR.removeprefix("#"),
        "archive_href": render.ARCHIVE_ANCHOR,
        "asset": render.ASSET_BASE_URL,
        "promo_asset": render.PROMO_ASSET_BASE_URL,
        "promo_url": render.PROMO_URL,
        "web_font_file": render.WEB_FONT_FILE,
        "share_image": render.SHARE_IMAGE,
        "share_text": render.SHARE_TEXT,
        "share_url": render.SITE_URL,
    }


def _unsubscribe_context() -> dict:
    """D-12: the confirm page lives one level down, so its nav links climb with ../."""
    return {
        **_home_context([]),
        "subscribe_url": None,  # no subscribe CTA on the way out
        "share_url": None,
        "visit_endpoint": None,  # the link carries a token: load nothing extra here
        "home_href": "../",
        "archive_href": "../" + render.ARCHIVE_ANCHOR,
        "endpoint": unsubscribe.UNSUBSCRIBE_ENDPOINT,
        "token_len": unsubscribe.TOKEN_LEN,
    }


def _privacy_context() -> dict:
    """D-05: /privacy/ lives one level down too. Its nav 구독하기 (only with the endpoint
    set) goes back to the home form."""
    return {
        **_home_context([]),
        "visit_endpoint": None,  # this page stays free of scripts
        "share_url": PRIVACY_URL,
        "home_href": "../",
        "archive_href": "../" + render.ARCHIVE_ANCHOR,
    }


# /search/ (owner request 2026-11-05): the browser queries the public HF Papers search API.
SEARCH_API = "https://huggingface.co/api/papers/search"
SEARCH_LIMIT = 30
# 성능 비교 tab: only models whose card carries evaluation results (filter=model-index).
MODELS_API = "https://huggingface.co/api/models"
MODELS_LIMIT = 50


def _search_context() -> dict:
    """/search/ lives one level down, like /privacy/; its nav climbs with ../."""
    return {
        **_home_context([]),
        "home_href": "../",
        "archive_href": "../" + render.ARCHIVE_ANCHOR,
        "share_url": render.SITE_URL + "search/",
        "search_api": SEARCH_API,
        "search_limit": SEARCH_LIMIT,
        "models_api": MODELS_API,
        "models_limit": MODELS_LIMIT,
    }


def mail_payload(issues: list[Issue], mode: Literal["send", "welcome"]) -> dict:
    """D-03, D-04: what Apps Script fills and sends (04.1-02 contract): "welcome" to a new
    reader, "send" to the whole list when the owner runs sendIssue.

    Built only from the newest published issue plus constants, never recipient data.
    With no issue, or when the mail is too large, Apps Script gets issue_id null
    and sends nothing."""
    null = {"version": 1, "issue_id": None}
    if not issues:
        return null
    issue = issues[0]
    try:
        mail = render.render_slots(issue, mode)
    except RenderTooLarge as e:
        # The message is "bytes=<n>" and holds only the size.
        log.info("%s=too_large bytes=%s", mode, str(e).removeprefix("bytes="))
        return null
    return {
        "version": 1,
        "issue_id": issue.issue_id,
        "subject": mail["subject"],
        "html": mail["html"],
        "text": mail["text"],
        "slots": {"greeting": render.GREETING_SLOT, "unsubscribe_url": render.UNSUB_SLOT},
        "unsubscribe_page": render.SITE_URL + "unsubscribe/?t=",
        "endpoint": unsubscribe.UNSUBSCRIBE_ENDPOINT,  # read at call time (one switch)
        "from_name": render.BRAND,
    }


def build_site() -> list[Path]:
    """Regenerate every issue page, the home page, the unsubscribe confirm page, the
    privacy page, the search page and the two mail payloads. Returns the written paths."""
    issues = load_issues()
    docs = docs_dir()
    written: list[Path] = []
    for issue in issues:
        path = docs / "issues" / issue.issue_id / "index.html"
        store.write_text(path, render.render_web_issue(issue))
        written.append(path)
    home = _web_env.get_template("home.html.j2").render(**_home_context(issues))
    path = docs / "index.html"
    store.write_text(path, home)
    written.append(path)
    page = _web_env.get_template("unsubscribe.html.j2").render(**_unsubscribe_context())
    path = docs / "unsubscribe" / "index.html"
    store.write_text(path, page)
    written.append(path)
    page = _web_env.get_template("privacy.html.j2").render(**_privacy_context())
    path = docs / "privacy" / "index.html"
    store.write_text(path, page)
    written.append(path)
    page = _web_env.get_template("search.html.j2").render(**_search_context())
    path = docs / "search" / "index.html"
    store.write_text(path, page)
    written.append(path)
    for mode, name in (("welcome", "latest.json"), ("send", "weekly.json")):
        payload = mail_payload(issues, mode)
        path = docs / "welcome" / name
        store.write_text(path, json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n")
        written.append(path)
    return written
