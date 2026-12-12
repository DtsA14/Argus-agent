"""SPEC_PRD_ROOM_F71 Rev 1: "Setujui PRD" and the reply box ("Ubah") in the PRD room. The real room slice of app.js runs in node with the page's two existing
doors it calls (acceptButton + buildAcceptPanel, issueReplyBox), on a tiny DOM that tracks parents (tests/chat_ui_smoke_room_f71.js); prepare and get are recorded.
Skipped without `node`."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
APP = HERE.parent / "router" / "chat_static" / "app.js"
JS = APP.read_text()
PJ = "j20261212_010000_f710"


@pytest.fixture(scope="module")
def out():
    if shutil.which("node") is None:
        pytest.skip("node is not installed")
    r = subprocess.run(["node", str(HERE / "chat_ui_smoke_room_f71.js"), str(APP)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_every_button_the_script_pressed_was_there(out):
    assert out["missing"] == []


def test_setujui_prd_opens_the_servers_panel_and_only_its_own_button_prepares_the_existing_plan_accept_body(out):
    assert out["setujui"] == 1 and out["prepBefore"] == 0
    assert out["acceptGets"] == [f"/api/approve/prd/{PJ}"] and out["panelsOpen"] == 1 and out["prepAfterOpen"] == 0
    assert [json.loads(x) for x in out["acceptBody"]] == [{"action": "plan_accept", "job": PJ, "auto_next": "1"}]
    assert out["panelsClosed"] == 0                                                         # a second press closes it


def test_the_open_panel_survives_a_redraw_in_the_accept_card(out):
    assert out["panelKept"] is True and out["panelInHead"] == "article"


def test_the_plan_card_is_inside_the_header_fold(out):
    assert out["planFolded"] == 0 and out["plan"] == 1 and out["showPlan"] == [PJ]           # F82: Atha's decision 2, kept but folded


def test_the_questions_come_first_and_the_reply_and_setujui_come_after_the_issues(out):
    o = out["order"]
    assert -1 not in o and o == sorted(o), o                                                   # F82: questions box, issues, PRD fold, reply card, accept card, data line, back
    assert out["openAsk"] is True
    assert out["jumped"] == [1, 0]                                                            # Jawab di bawah only scrolls to the box; it prepares nothing


def test_the_reply_box_sends_exactly_the_prd_reply_body_with_the_typed_text(out):
    assert out["replyBtn"] == [True] and out["replyLabel"] is True and out["replyEnabled"] is False
    assert [json.loads(x) for x in out["replyBody"]] == [{"action": "prd_reply", "job": PJ, "message": "ubah judul"}]
    assert out["replyKept"] is True


def test_ubah_starts_an_empty_box_with_the_issue_number_and_sends_nothing(out):
    assert out["ubahPrd"] == 2                                                              # the two issues of the newest version
    value, disabled, prepared, focused = out["prefixed"]
    assert value == "Issue 2: " and disabled is True and prepared == 0 and focused is False  # a prefix alone is never prepared; the focus stays put (only the drawer moves it)
    assert out["prefixedMore"] is False
    assert out["notOverwritten"] == "Issue 2: judulnya lebih pendek"                        # a box with text is not changed by another Ubah
    assert out["prefillOdd"] == ""                                                          # only an integer of 1 or more is written


def test_an_older_version_has_no_ubah(out):
    assert out["ubahOld"] == 0


def test_when_setujui_and_the_reply_box_show(out):
    # [Setujui PRD, reply boxes, Ubah buttons, plan card button (header fold open), "already has a queue" line, Progres tab]
    c = out["cases"]
    assert c["textOnly"] == [0, 1, 2, 0, False, 0]                 # no plan to accept; a text PRD can be answered
    assert c["writing"] == [0, 0, 0, 1, False, 0]
    assert c["failedNoVersion"] == [0, 1, 0, 1, False, 0]          # a failed write is answered even with no folder
    for k in ("waiting", "stopped", "done"):
        assert c[k] == [0, 0, 0, 1, True, 1], k                    # a running queue: nothing to accept, a reply would be refused by the server
    for k in ("pending", "pendingOther", "unread"):
        assert c[k] == [1, 0, 0, 1, True, 1], k                    # the server judges the accept; no reply while a queue exists; Progres from Make queue on (F82, Atha's decision 1)


def test_the_panel_is_let_go_when_the_plan_moves_on_when_hidden_and_after_a_confirm(out):
    assert out["keptOnSameReload"] == 1
    assert out["goneWhenMoved"] == [0, True] and out["goneWhenHidden"] == [0, True]
    assert out["fresh"] == [0, True, ""]                           # the fresh reload after a confirm drops the panel and the kept reply box
    assert out["goneWhenQueued"] == [1, 0, True]                   # the plan moved on (a queue was made) while the button still shows: the old panel is let go
    assert out["goneWithItsButton"] == [0, 0, True]                # never a panel without its button


def test_the_live_approval_label_is_in_the_room_only_and_the_old_label_is_gone():
    room = JS[JS.index("  // ---- ROOM:"):JS.index("  // ---- /ROOM")]
    assert JS.count('"Setujui PRD"') == 1 and 'acceptButton(id, "Setujui PRD")' in room
    assert "Accept plan" not in JS and "setujui" not in JS
    assert JS.count("acceptButton(") == 2                          # its definition and the room's one call; the foreman calls it no more


def test_the_one_prefix_write_is_inside_the_reply_box_and_takes_an_integer():
    box = JS.split("function issueReplyBox(job, extra, action, opts) {")[1].split("\n  }\n")[0]
    assert 'if (typeof n !== "number" || !Number.isInteger(n) || n < 1) { return; }' in box
    assert 'if (ta.value.trim() === "") { ta.value = "Issue " + n + ": "; }' in box
    assert len(re.findall(r"\bta\.value\s*=[^=]", JS)) == 1


def test_the_plain_cards_carry_the_live_ubah_and_the_prd_fold_none(out):
    assert out["plainUbah"] == 2 and out["plainUbahOpen"] == 2 and out["plainPrefix"] == "Issue 2: "


def test_no_progres_tab_without_a_queue_and_no_ubah_in_the_diff_or_on_an_unread_version(out):
    assert out["progresNoQueue"] == 0 and out["tabFallback"] == ["prd", 0]
    assert out["ubahInDiff"] == 0 and out["ubahWhy"] == 0


def test_a_new_version_lets_go_of_the_old_panel_and_box(out):
    assert out["newVersion"] == [1, 0, True, ""]


def test_the_box_says_what_a_reply_does_and_a_text_only_plan_has_no_approval_to_lose(out):
    assert out["label"] == [True, True]
    assert out["textOnlyLabel"] == [True, False]
