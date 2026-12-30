"""sendTest and sendIssue in apps_script/Code.gs, run under node (tests/apps_script_send.js)
with stand-ins for the Sheet, the script properties and Resend. No network, no real mail."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from newsletter import web
from newsletter.delivery import unsubscribe

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node is not installed")


@pytest.fixture
def out(tmp_path, issue_w44, monkeypatch) -> dict:
    monkeypatch.setattr(
        unsubscribe, "UNSUBSCRIBE_ENDPOINT", "https://script.google.com/macros/s/X/exec"
    )
    paths = []
    for mode in ("send", "welcome"):
        path = tmp_path / f"{mode}.json"
        path.write_text(json.dumps(web.mail_payload([issue_w44], mode)), encoding="utf-8")
        paths.append(str(path))
    run = subprocess.run(
        [NODE, str(ROOT / "tests" / "apps_script_send.js"), str(ROOT / "apps_script" / "Code.gs")]
        + paths,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout)


def test_send_scenarios(out, issue_w44):
    issue = issue_w44.issue_id
    # Nothing goes to readers before the owner has seen this exact mail.
    assert out["untested"]["tries"] == 0 and "sendTest를 먼저" in out["untested"]["logs"][0]
    assert out["test"]["to"] == ["owner"]
    assert out["test"]["subject"] == "[테스트] " + issue_w44.headline_ko
    assert out["test"]["sends"] == 0
    assert out["changed"]["to"] == [] and out["nextUntested"]["to"] == []

    full = out["full"]
    assert full["to"] == ["r1", "r2", "r3"]
    assert full["subject"] == issue_w44.headline_ko  # no prefix, not the welcome mail
    assert full["greeted"] and full["link"]
    assert not full["slots"] and not full["welcomeRow"]
    assert full["from"].endswith("<newsletter@modaklog.characterplanner.co.kr>")
    assert full["headers"]["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    assert len(set(full["keys"])) == 3 and all(k.startswith(issue + "/") for k in full["keys"])
    assert full["rows"][0] == ["id", "issue_id", "at", "via"]
    assert "@" not in json.dumps(full["rows"])  # ids only
    assert "보냄 3명" in full["logs"][0] and "발송이 끝났어요" in full["logs"][0]

    # A second run mails nobody; the next issue goes to everyone again.
    assert out["again"]["to"] == [] and "이미 받음 3명" in out["again"]["logs"][0]
    assert out["nextIssue"]["to"] == ["r1", "r2", "r3"]
    assert out["nextIssue"]["sends"] == 3  # one row per reader, not one per issue
    assert out["forgotten"] == [0, 0, 1]  # 구독 해지 keeps only the unsubscribed id


def test_only_the_owner_can_send(out):
    for who in ("", "visitor@example.com"):
        assert out["visitor" + who] == {"to": [], "logs": [], "tries": 0, "sends": 0}


def test_a_stopped_send_goes_on_where_it_ended(out):
    assert out["quota"]["to"] == ["r1"]
    assert "남음 2명" in out["quota"]["logs"][0] and "이어서" in out["quota"]["logs"][0]
    assert out["resumed"]["to"] == ["r2", "r3"]
    assert out["time"]["to"] == ["r1", "r2", "r3"] and "남음 2명" in out["time"]["logs"][0]


def test_refused_addresses(out):
    assert out["badAddress"]["to"] == ["r1", "r3"]
    assert "주소 오류 1명" in out["badAddress"]["logs"][0]
    assert out["allRefused"]["tries"] == 5  # a setup mistake does not run through the list


def test_readers_who_left_and_new_readers(out):
    assert out["left"]["to"] == ["r1"] and "건너뜀 2명" in out["left"]["logs"][0]
    # The queued reader is left to the welcome, which counts as this issue.
    assert out["welcome"]["to"] == ["r1", "new"]
    assert out["welcome"]["subjects"][1].startswith("[환영] ")
    assert out["welcome"]["via"] == ["weekly", "welcome"]


def test_busy_unreachable_site_and_gmail(out):
    assert out["busy"]["to"] == [] and out["site"]["tries"] == 0
    assert out["gmail"]["gmail"] == 4 and "Gmail" in out["gmail"]["logs"][0]
    # No address in any log line.
    assert "@" not in json.dumps([v["logs"] for v in out.values() if isinstance(v, dict)])
