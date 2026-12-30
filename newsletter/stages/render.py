"""Render an `Issue` to email HTML (inlined CSS) and plain text.

Layout follows the Figma page 뉴스레터_리뉴얼 (owner-approved 2026-12-30): ranks 1-3 as full
cards, rank 4 on as a short list in the email and as full cards on the public issue page.
"""

import math
import unicodedata
from datetime import timedelta
from typing import Literal

import css_inline
from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape
from markupsafe import Markup

from newsletter.delivery import unsubscribe
from newsletter.delivery.subscribers import DEFAULT_GREETING
from newsletter.errors import RenderTooLarge
from newsletter.schema import UNKNOWN, EvidenceLink, Issue, Item, ItemImage, LicenseInfo
from newsletter.stages.enrich import fmt_params
from newsletter.stages.highlight import SPACE_PREFIX
from newsletter.stages.verdicts import EVIDENCE_HOSTS, POC_GATED_LABEL
from newsletter.store import TEMPLATES_DIR

BRAND = "모닥로그 AI 리포트"
# Gmail clips messages near 102 KB; stay well under it (DSGN-04). Bytes, not characters.
MAX_EMAIL_BYTES = 90 * 1024
# D-03, D-04 (04.1): the welcome mail is rendered once here and published as
# docs/welcome/latest.json (the weekly mail as weekly.json); Apps Script fills these two slots per reader. Only A-Z and
# underscore, so Jinja autoescape and css_inline leave them alone (research Pitfall 5).
GREETING_SLOT = "__MODAK_GREETING__"
UNSUB_SLOT = "__MODAK_UNSUB_URL__"
# Room for the fill: a name of up to 40 characters, HTML-escaped, plus the token link.
WELCOME_MAX_BYTES = MAX_EMAIL_BYTES - 1024
# Written on every presentation <table> (D-14, template-version 7), and cells inherit it,
# so each byte counts once per table (~50 in the worst case, not ~215 cells as before).
# The Korean-named duplicate of Malgun Gothic stays dropped (research Pitfall 6).
FONT_STACK = "'IBM Plex Sans KR', 'Apple SD Gothic Neo', 'Malgun Gothic', sans-serif"
# Loaded only by clients that honor <link> web fonts (Apple Mail, iOS Mail); Gmail and
# Naver strip it and fall back to the system Korean fonts in FONT_STACK.
WEB_FONT_URL = (
    "https://fonts.googleapis.com/css2?family=IBM+Plex+Sans+KR:wght@400;500;700&display=swap"
)
# D-01, D-02: the GitHub Pages site. Issue pages live at SITE_URL + "issues/<issue_id>/"
# forever, since sent emails link there. 04-01 Task 1 (owner): 지난 호 보기 opens the
# home page's archive section, so id="archive" must stay on the home page. Mails sent
# before 2026-12-31 use the old address; scripts/build_moved_site.py keeps it working.
SITE_URL = "https://modaclog.github.io/ai_news/"
# The web pages use SUIT (OFL), served from this site (docs/assets/web/suit/).
WEB_FONT_FILE = SITE_URL + "assets/web/suit/SUIT-Variable.woff2"
# 분야: menu label, home-page anchor, in menu order. Every AiType must be here.
NAV_TYPES = [
    ("에이전트", "agent"),
    ("LLM", "llm"),
    ("이미지·영상", "visual"),
    ("비전", "vision"),
    ("음성", "audio"),
    ("멀티모달", "multimodal"),
    ("기타", "etc"),
]
TYPE_SLUGS = {**dict(NAV_TYPES), "이미지/비디오 생성": "visual"}
_INLINER = css_inline.CSSInliner(load_remote_stylesheets=False, keep_link_tags=True)
# D-09: versioned, never-overwritten public asset directory. v2 (brand 모닥로그 AI 리포트)
# swaps the top banner; v3 (2026-12-30) turns the three small otters into white-outlined
# stickers. v1 and v2 stay published for emails already sent.
ASSET_BASE_URL = SITE_URL + "assets/email/v5"
# Owner 2026-12-30: one banner promoting the owner's app, AI 그림일기 기로기, in the email
# (girogi-mail) and on the home page (girogi-wide, girogi-mobile). promo-v1 to promo-v4 stay
# published for mails already sent.
PROMO_ASSET_BASE_URL = SITE_URL + "assets/email/promo-v5"
# The picture and the line under a shared link (KakaoTalk and others, owner 2026-12-30).
SHARE_IMAGE = SITE_URL + "assets/web/share-v1.png"
SHARE_TEXT = "이번 주 주목받은 AI 모델을 쉽게 풀어 드려요. 매주 월요일 아침, 메일로 받아 보세요."
PROMO_URL = "https://play.google.com/store/apps/details?id=com.modaclog.girogi"
ARCHIVE_ANCHOR = "#archive"
# Max hashtags in the header (research Assumption A9).
HASHTAG_MAX = 3
# Every headline ends with this code-written tail (stages/headline.py).
_HEADLINE_TAIL = " 이번 주 AI 모델 "
# "이름: 설명" titles wider than this many Hangul characters break after the colon. 18 is about
# one line of a card on a phone; the English title is set smaller, so it gets one full mail line.
TITLE_LINE_MAX = 18
TITLE_EN_LINE_MAX = 44
_WEEKDAYS_KO = ("월요일", "화요일", "수요일", "목요일", "금요일", "토요일", "일요일")

_html_env = Environment(
    loader=FileSystemLoader(TEMPLATES_DIR),
    autoescape=select_autoescape(["html", "j2"]),
    undefined=StrictUndefined,
)
# The 활용 row sits in a labelled table, so the phrases drop their leading emoji there.
_html_env.filters["plain"] = lambda phrase: phrase.split(" ", 1)[1]
_text_env = Environment(
    loader=FileSystemLoader(TEMPLATES_DIR),
    autoescape=False,
    undefined=StrictUndefined,
    keep_trailing_newline=True,
)


def _hashtags(issue: Issue) -> list[str]:
    tags: list[str] = []
    for it in issue.items:
        tag = "#" + it.ai_type.replace(" ", "")
        if tag not in tags:
            tags.append(tag)
        if len(tags) == HASHTAG_MAX:
            break
    return tags


def date_line(issue: Issue) -> str:
    """Send date = the Monday after the KST week (Pitfall 9: never runner time)."""
    d = issue.week_end + timedelta(days=1)
    return f"{d:%Y.%m.%d} {_WEEKDAYS_KO[d.weekday()]}"


def headline_lines(headline: str) -> list[str]:
    """The title breaks before the fixed tail: hook, then 이번 주 AI 모델 N."""
    hook, tail, n = headline.rpartition(_HEADLINE_TAIL)
    return [hook, tail.strip() + " " + n] if hook else [headline]


def title_lines(title: str, limit: int = TITLE_LINE_MAX) -> list[str]:
    """A long "이름: 설명" title breaks after its first colon; any other title stays whole."""
    name, sep, rest = title.partition(": ")
    # A Latin letter, digit or space is a little over half as wide as a Hangul character.
    width = sum(1 if unicodedata.east_asian_width(c) in "WF" else 0.55 for c in title)
    if not (sep and name.strip() and rest.strip()) or width <= limit:
        return [title]
    return [name + ":", rest.strip()]


def title_html(title: str, limit: int = TITLE_LINE_MAX) -> Markup:
    # The space before <br> keeps the words apart when the title is copied or read aloud.
    return Markup(" <br>").join(title_lines(title, limit))


_html_env.filters["title_lines"] = title_html


def fit_image(image: ItemImage, max_width: int) -> tuple[int, int]:
    """Display size inside a card: never wider than the card, never enlarged."""
    if image.width <= max_width:
        return image.width, image.height
    return max_width, max(1, round(image.height * max_width / image.width))


def _info_rows(it: Item) -> list[tuple[str, str]]:
    """D-10: 모델 정보 rows with a known value; stored UNKNOWN values stay in the Issue."""
    mi = it.model_info
    rows = [
        ("유형", mi.kind_ko),
        ("구조", mi.architecture_ko),
        ("크기", mi.size),
        ("학습 데이터", mi.training_data),
        ("공개 범위", mi.release),
    ]
    return [(label, value) for label, value in rows if value != UNKNOWN]


# D-01, D-05: fixed code phrases for the one-line verdict row; never Claude text.
COMMERCIAL_PHRASES = {
    "가능": "💼 상업 이용 가능",
    "조건부": "💼 조건부 상업 이용",
    "불가": "💼 상업 이용 불가",
}
# D-09: only the code license is known, so the weights may differ.
COMMERCIAL_CODE_ONLY_PHRASE = "💼 코드 상업 이용 가능"
# D-11: 해당 없음 is hidden in the email.
CLAUDE_GPT_PHRASES = {
    "직접 사용": "🤖 Claude/GPT에서 바로 써요",
    "기법 적용 가능": "🤖 Claude/GPT 기법 적용",
}
# D-02: at most one license link per card, and only a short one.
EVIDENCE_LINK_MAX = 200
POC_PHRASES = {
    "바로 가능": "🧪 바로 써볼 수 있어요",
    "코드만": "🧪 코드만 공개됐어요",
    "논문만": "🧪 아직 논문만 있어요",
}
POC_GATED_PHRASE = "🧪 승인 받고 써볼 수 있어요"


def _poc_phrase(it: Item) -> str | None:
    p = it.poc
    if p.verdict == "바로 가능" and p.evidence and p.evidence[0].label == POC_GATED_LABEL:
        return POC_GATED_PHRASE
    return POC_PHRASES.get(p.verdict)


def _commercial_phrase(it: Item) -> str | None:
    c = it.commercial
    if c.verdict == "가능" and c.weights_license is None and c.code_license is not None:
        return COMMERCIAL_CODE_ONLY_PHRASE
    return COMMERCIAL_PHRASES.get(c.verdict)


def _gpu_phrase(it: Item) -> str | None:
    hw = it.hardware
    if hw.est_vram_gb is None or hw.local_run == UNKNOWN:
        return None
    n = math.ceil(hw.est_vram_gb)
    if hw.local_run == "가능":
        return f"🖥️ 개인 GPU 약 {n}GB"
    if hw.local_run == "제한적":
        return f"🖥️ 서버 GPU 약 {n}GB"
    return f"🖥️ GPU 여러 장 필요 (약 {n}GB)"


def verdict_line(it: Item) -> list[str]:
    """D-01: known verdicts only, in display order; 확인 필요 is omitted."""
    phrases = [
        _commercial_phrase(it),
        _poc_phrase(it),
        _gpu_phrase(it),
        CLAUDE_GPT_PHRASES.get(it.claude_gpt.verdict),
    ]
    return [p for p in phrases if p]


def license_link(it: Item) -> str | None:
    """D-02: the evidence URL of the side that set the 상업 verdict, when it is shown."""
    if _commercial_phrase(it) is None or not it.commercial.evidence:
        return None
    url = it.commercial.evidence[0].url
    if len(url) > EVIDENCE_LINK_MAX or not url.startswith(EVIDENCE_HOSTS):
        return None
    return url


def _license_row(label: str, lic: LicenseInfo | None) -> dict:
    if lic is None:
        return {"label": label, "value": UNKNOWN, "url": None}
    url = lic.source_url
    if url is not None and not url.startswith(EVIDENCE_HOSTS):
        url = None  # T-04-05: link only HF/GitHub sources, like the evidence line
    return {"label": label, "value": lic.spdx_id or lic.name or UNKNOWN, "url": url}


def _with_reason(verdict: str, reason: str | None) -> str:
    return f"{verdict} · {reason}" if reason else verdict


def _gpu_detail(it: Item) -> str:
    """GPU basis value: code-decided local_run, VRAM rounded up as in the card, params as in
    모델 정보 (fmt_params). 확인 필요 when none is known."""
    hw = it.hardware
    parts = []
    if hw.local_run != UNKNOWN:
        parts.append(f"로컬 실행 {hw.local_run}")
    if hw.est_vram_gb is not None:
        parts.append(f"약 {math.ceil(hw.est_vram_gb)}GB")
    if hw.param_count is not None:
        parts.append(f"{fmt_params(hw.param_count)} 파라미터")
    return " · ".join(parts) or UNKNOWN


def basis_rows(it: Item) -> list[dict]:
    """D-05: the web-only 판정 근거 rows. Values are the code-decided verdicts plus the
    stored reason_ko text; nothing here decides a verdict. 해당 없음 hides Claude/GPT (D-11)."""
    c = it.commercial
    rows = [
        {"label": "상업 이용", "value": _with_reason(c.verdict, c.reason_ko), "url": None},
        _license_row("코드 라이선스", c.code_license),
        _license_row("가중치 라이선스", c.weights_license),
        {
            "label": "바로 써보기",
            "value": _with_reason(it.poc.verdict, it.poc.reason_ko),
            "url": None,
        },
        {"label": "GPU", "value": _gpu_detail(it), "url": None},
    ]
    cg = it.claude_gpt
    if cg.verdict != "해당 없음":
        rows.append(
            {"label": "Claude/GPT", "value": _with_reason(cg.verdict, cg.reason_ko), "url": None}
        )
    return rows


def basis_links(it: Item) -> list[EvidenceLink]:
    """D-05: HF/GitHub evidence behind the verdicts, deduped by url in first-seen order."""
    seen: set[str] = set()
    links: list[EvidenceLink] = []
    for ev in (*it.commercial.evidence, *it.poc.evidence, *it.hardware.evidence):
        if ev.url in seen or not ev.url.startswith(EVIDENCE_HOSTS):
            continue
        seen.add(ev.url)
        links.append(ev)
    return links


def demo_label(url: str) -> str:
    """Highlight link text (schema v4): an HF Space is a demo, anything else a project page."""
    return "데모 써보기" if url.startswith(SPACE_PREFIX) else "프로젝트 페이지"


def rest_title(n: int) -> str | None:
    """D-04, D-21: the rest section names how many follow the Top 3; none when N <= 3."""
    if n <= 3:
        return None
    if n == 4:
        return "놓치면 아쉬운 모델 하나 더 ⚡️"
    return f"놓치면 아쉬운 모델 {n - 3} ⚡️"


def basis_note(issue: Issue) -> str:
    """Section subtitle. An item without stars was ranked by upvotes (D-03, D-17)."""
    if any(it.github_stars is None for it in issue.items):
        return "GitHub star 기준 (코드 없는 논문은 Hugging Face 추천 수)"
    return "GitHub star 기준"


def issue_url(issue_id: str) -> str:
    """D-02: the fixed public URL of one issue page."""
    return SITE_URL + "issues/" + issue_id + "/"


def archive_url() -> str:
    """D-07: where 지난 호 보기 lands (the home page's archive section)."""
    return SITE_URL + ARCHIVE_ANCHOR


def _context(
    issue: Issue,
    greeting: str,
    *,
    web: bool = False,
    unsubscribe_url: str | None = None,
    welcome: bool = False,
) -> dict:
    return {
        "issue": issue,
        "web": web,
        # D-03: the welcome line row, email only.
        "welcome": welcome and not web,
        # D-11: per-recipient link, email only; the web copy always passes None (D-06).
        "unsubscribe_url": None if web else unsubscribe_url,
        # D-09: the email footer 구독하기 link for forwarded mail, only once the Apps Script
        # endpoint is live. Read at call time, so setting the endpoint turns it on.
        # The issue page uses it only to show 구독하기 in the site menu.
        "subscribe_url": (
            SITE_URL + "#subscribe" if unsubscribe.UNSUBSCRIBE_ENDPOINT is not None else None
        ),
        # The site menu (web/_nav.html.j2) on the issue page.
        "visit_endpoint": unsubscribe.UNSUBSCRIBE_ENDPOINT if web else None,
        "home_href": SITE_URL,
        "archive_href": archive_url(),
        "nav_types": NAV_TYPES,
        "web_font_file": WEB_FONT_FILE,
        "greeting": greeting,
        "brand": BRAND,
        "font": Markup(FONT_STACK),  # trusted constant; keeps quotes unescaped in style=
        "web_font_url": WEB_FONT_URL,
        "asset": ASSET_BASE_URL,
        "promo_asset": PROMO_ASSET_BASE_URL,
        "promo_url": PROMO_URL,
        "site_url": SITE_URL,
        # The issue page only (web/_share.html.j2).
        "share_image": SHARE_IMAGE,
        "share_title": issue.headline_ko,
        "share_text": issue.trend_ko or issue.items[0].summary_ko,
        "share_url": issue_url(issue.issue_id),
        "issue_url": issue_url(issue.issue_id),
        "archive_url": archive_url(),
        "hashtags": _hashtags(issue),
        "date_line": date_line(issue),
        "top3": issue.items[:3],
        "rest": issue.items[3:],
        "rest_title": rest_title(len(issue.items)),
        "basis_note": basis_note(issue),
        "info_rows": {it.rank: _info_rows(it) for it in issue.items},
        "verdict_lines": {it.rank: verdict_line(it) for it in issue.items},
        "license_links": {it.rank: license_link(it) for it in issue.items},
        "demo_label": demo_label,
        "headline_lines": headline_lines(issue.headline_ko),
        "title_en_max": TITLE_EN_LINE_MAX,
        "fit_image": fit_image,
        # D-05: web only, so the email pays no bytes for the 판정 근거 block.
        "basis_rows": {it.rank: basis_rows(it) for it in issue.items} if web else {},
        "basis_links": {it.rank: basis_links(it) for it in issue.items} if web else {},
    }


def render_html(
    issue: Issue, greeting: str, *, unsubscribe_url: str | None = None, welcome: bool = False
) -> str:
    html = _html_env.get_template("email.html.j2").render(
        **_context(issue, greeting, unsubscribe_url=unsubscribe_url, welcome=welcome)
    )
    html = _INLINER.inline(html)
    n = len(html.encode("utf-8"))
    if n >= MAX_EMAIL_BYTES:
        # Message holds only the size; never content or recipient data.
        raise RenderTooLarge(f"bytes={n}")
    return html


def render_web_issue(issue: Issue) -> str:
    """D-06: the public web copy of an issue. Fixed greeting, no reply or unsubscribe line,
    no recipient data. Not inlined and not size-gated (research Pattern 2)."""
    return _html_env.get_template("email.html.j2").render(
        **_context(issue, DEFAULT_GREETING, web=True, unsubscribe_url=None)
    )


def render_text(
    issue: Issue, greeting: str, *, unsubscribe_url: str | None = None, welcome: bool = False
) -> str:
    return _text_env.get_template("email.txt.j2").render(
        **_context(issue, greeting, unsubscribe_url=unsubscribe_url, welcome=welcome)
    )


def render_slots(issue: Issue, mode: Literal["send", "welcome"]) -> dict:
    """D-03, D-04: the weekly or the welcome mail with the greeting and unsubscribe link
    left as slots, for Apps Script to fill per reader.
    Raises RenderTooLarge (size only) when the html leaves no room for the fill."""
    welcome = mode == "welcome"
    html = render_html(issue, GREETING_SLOT, unsubscribe_url=UNSUB_SLOT, welcome=welcome)
    n = len(html.encode("utf-8"))
    if n >= WELCOME_MAX_BYTES:
        raise RenderTooLarge(f"bytes={n}")
    return {
        "subject": build_subject(issue, mode),
        "html": html,
        "text": render_text(issue, GREETING_SLOT, unsubscribe_url=UNSUB_SLOT, welcome=welcome),
    }


def build_subject(issue: Issue, mode: Literal["preview", "test", "send", "welcome"]) -> str:
    """D-12 / DLVR-07: the issue headline; `[TEST] ` prefix only in test mode,
    `[환영] ` in the welcome mail (D-03)."""
    subject = issue.headline_ko
    if mode == "test":
        subject = "[TEST] " + subject
    elif mode == "welcome":
        subject = "[환영] " + subject
    # Header injection guard: no CR/LF may reach the Subject header.
    return subject.replace("\r", " ").replace("\n", " ")
